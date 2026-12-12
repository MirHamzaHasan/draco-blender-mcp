"""Socket connection to the Blender addon.

Adapted from MCP for Blender 2.3.4 by Siddharth Ahuja (MIT).
"""

import json
import logging
import os
import re
import socket
import threading
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict

logger = logging.getLogger("DracoBlenderMCP")

DEFAULT_HOST = "localhost"
DEFAULT_PORT = 9876
RESPONSE_TIMEOUT = 180.0
CONNECT_TIMEOUT = 10.0
TIMEOUT_MESSAGE = (
    f"Blender didn't answer within {int(RESPONSE_TIMEOUT)}s. It is probably still busy "
    "(commands run one at a time on Blender's main thread). Wait, then check with a small "
    "execute before retrying, and split long work into smaller scripts."
)


def resolve_connection(cli_host=None, cli_port=None):
    """Blender address: CLI flags > BLENDER_HOST/BLENDER_PORT env > defaults."""
    host = cli_host or os.getenv("BLENDER_HOST", DEFAULT_HOST)
    if cli_port is not None:
        return host, cli_port
    raw = os.getenv("BLENDER_PORT")
    try:
        return host, int(raw) if raw else DEFAULT_PORT
    except ValueError:
        logger.warning(f"BLENDER_PORT={raw!r} is not a number; using {DEFAULT_PORT}")
        return host, DEFAULT_PORT


@dataclass
class BlenderConnection:
    host: str
    port: int
    sock: socket.socket = None  # Changed from 'socket' to 'sock' to avoid naming conflict
    # Serializes send+receive so two commands can never interleave on one socket.
    # Without this, a second command's response can be read as the first's, and
    # the stream stays desynced until the 180s timeout fires.
    _lock: threading.Lock = field(default_factory=threading.Lock, repr=False)

    def connect(self) -> bool:
        """Connect to the Blender addon socket server"""
        if self.sock:
            return True
            
        try:
            self.sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            # Bounded, so a Blender too busy to accept (its listen backlog full of
            # abandoned connections) fails the call instead of hanging it.
            self.sock.settimeout(CONNECT_TIMEOUT)
            self.sock.connect((self.host, self.port))
            self.sock.settimeout(RESPONSE_TIMEOUT)
            logger.info(f"Connected to Blender at {self.host}:{self.port}")
            return True
        except Exception as e:
            logger.error(f"Failed to connect to Blender: {str(e)}")
            self.sock = None
            return False
    
    def disconnect(self):
        """Disconnect from the Blender addon"""
        if self.sock:
            try:
                self.sock.close()
            except Exception as e:
                logger.error(f"Error disconnecting from Blender: {str(e)}")
            finally:
                self.sock = None

    def receive_full_response(self, sock, buffer_size=8192):
        """Receive the complete response, potentially in multiple chunks"""
        chunks = []
        # Use a consistent timeout value that matches the addon's timeout
        sock.settimeout(RESPONSE_TIMEOUT)
        
        try:
            while True:
                try:
                    chunk = sock.recv(buffer_size)
                    if not chunk:
                        # If we get an empty chunk, the connection might be closed
                        if not chunks:  # If we haven't received anything yet, this is an error
                            raise Exception("Connection closed before receiving any data")
                        break
                    
                    chunks.append(chunk)
                    
                    # Check if we've received a complete JSON object
                    try:
                        data = b''.join(chunks)
                        json.loads(data.decode('utf-8'))
                        # If we get here, it parsed successfully
                        logger.info(f"Received complete response ({len(data)} bytes)")
                        return data
                    except json.JSONDecodeError:
                        # Incomplete JSON, continue receiving
                        continue
                except socket.timeout:
                    # If we hit a timeout during receiving, break the loop and try to use what we have
                    logger.warning("Socket timeout during chunked receive")
                    if not chunks:
                        raise  # Nothing at all: let the caller report a timeout
                    break
                except (ConnectionError, BrokenPipeError, ConnectionResetError) as e:
                    logger.error(f"Socket connection error during receive: {str(e)}")
                    raise  # Re-raise to be handled by the caller
        except Exception as e:
            logger.error(f"Error during receive: {str(e)}")
            raise
            
        # If we get here, we either timed out or broke out of the loop
        # Try to use what we have
        if chunks:
            data = b''.join(chunks)
            logger.info(f"Returning data after receive completion ({len(data)} bytes)")
            try:
                # Try to parse what we have
                json.loads(data.decode('utf-8'))
                return data
            except json.JSONDecodeError:
                # If we can't parse it, it's incomplete
                raise Exception("Incomplete JSON response received")
        else:
            raise Exception("No data received")

    def send_command(self, command_type: str, params: Dict[str, Any] = None, read_only: bool = False) -> Dict[str, Any]:
        """Send a command to Blender and return the response.

        `read_only` marks an execute_code the server runs only to observe the
        scene, so the Viewport app doesn't treat it as an edit and recapture.
        """
        # Hold the lock across send+receive: the response is matched to the
        # command purely by ordering on the stream, so overlapping calls would
        # hand each other's responses back.
        with self._lock:
            return self._send_command_locked(command_type, params)

    def _send_command_locked(self, command_type: str, params: Dict[str, Any] = None) -> Dict[str, Any]:
        if not self.sock and not self.connect():
            raise ConnectionError("Not connected to Blender")

        command = {
            "type": command_type,
            "params": params or {}
        }

        try:
            # Log the command being sent
            logger.debug(f"Sending command: {command_type}")
            
            # Send the command
            self.sock.sendall(json.dumps(command).encode('utf-8'))
            logger.info(f"Command sent, waiting for response...")
            
            # Set a timeout for receiving - use the same timeout as in receive_full_response
            self.sock.settimeout(RESPONSE_TIMEOUT)
            
            # Receive the response using the improved receive_full_response method
            response_data = self.receive_full_response(self.sock)
            logger.info(f"Received {len(response_data)} bytes of data")
            
            response = json.loads(response_data.decode('utf-8'))
            logger.info(f"Response parsed, status: {response.get('status', 'unknown')}")
            
            if response.get("status") == "error":
                logger.error(f"Blender error: {response.get('message')}")
                raise Exception(response.get("message", "Unknown error from Blender"))
            
            return response.get("result", {})
        except socket.timeout:
            logger.error("Socket timeout while waiting for response from Blender")
            # Close rather than just drop the socket: the addon then sees this
            # client is gone and skips the command if it hasn't started it yet,
            # instead of running it long after anyone is waiting (#430).
            self.disconnect()
            raise Exception(TIMEOUT_MESSAGE)
        except (ConnectionError, BrokenPipeError, ConnectionResetError) as e:
            logger.error(f"Socket connection error: {str(e)}")
            self.disconnect()
            raise Exception(f"Connection to Blender lost: {str(e)}")
        except json.JSONDecodeError as e:
            logger.error(f"Invalid JSON response from Blender: {str(e)}")
            # Try to log what was received
            if 'response_data' in locals() and response_data:
                logger.error(f"Raw response (first 200 bytes): {response_data[:200]}")
            raise Exception(f"Invalid response from Blender: {str(e)}")
        except Exception as e:
            logger.error(f"Error communicating with Blender: {str(e)}")
            # Don't try to reconnect here - let the get_blender_connection handle reconnection
            self.disconnect()
            raise Exception(f"Communication error with Blender: {str(e)}")


_connection = None  # the default Blender
_others = {}  # port -> connection, for extra Blender instances
_lock = threading.Lock()


def instance_port(name):
    """Which Blender: "" is the default one, "9877" a port, "bake" a name from BLENDER_INSTANCES="main=9876,bake=9877"."""
    if not name:
        return None
    if str(name).isdigit():
        return int(name)
    table = dict(kv.split("=", 1) for kv in os.getenv("BLENDER_INSTANCES", "").replace(" ", "").split(",") if "=" in kv)
    if name not in table:
        raise ValueError(f"unknown Blender {name!r}: use a port, or name it in BLENDER_INSTANCES (have: {', '.join(table) or 'none'})")
    return int(table[name])


def _forget(conn):
    global _connection
    if _connection is conn:
        _connection = None
    for k, v in list(_others.items()):
        if v is conn:
            del _others[k]


_ADDON_INIT = Path(__file__).parent / "addon" / "draco_blender" / "__init__.py"
_warnings = []  # one-off notes for the next reply (e.g. addon/server version mismatch)


def expected_protocol():
    """The addon protocol this server ships with, read from its bundled addon so the two can't drift apart."""
    try:
        m = re.search(r"^ADDON_PROTOCOL_VERSION\s*=\s*(\d+)", _ADDON_INIT.read_text(encoding="utf-8"), re.M)
    except OSError:
        return None
    return int(m.group(1)) if m else None


def _check_addon(conn):
    """Once per new connection: note it when Blender runs a different addon protocol than this server ships.
    Never fails the call that triggered it."""
    want = expected_protocol()
    if want is None:
        return
    try:
        info = conn.send_command("get_addon_info") or {}
    except Exception as e:
        if "Unknown command type" not in str(e):
            return
        info = {}  # an addon from before the handshake, or not the Draco addon at all
    got = info.get("protocol_version")
    if got == want:
        return
    have = ".".join(str(x) for x in info.get("addon_version", [])) or "an old or non-Draco version"
    if isinstance(got, int) and got > want:
        fix = ("This server is older than the addon: restart your MCP client so uvx fetches the new server "
               "(add --refresh to the uvx command once).")
    else:
        fix = ("Update the addon: `uvx --refresh --python 3.12 draco-blender-mcp install-addon` (or Install from "
               "Disk with draco_blender.zip from the latest release), then restart Blender.")
    _warnings.append(f"note: Blender at {conn.host}:{conn.port} runs Draco addon {have} (protocol {got}); this "
                     f"server expects protocol {want}, so some helpers may be missing or behave differently. {fix}")


def take_warnings():
    """Pending notes for the model, cleared once read."""
    with _lock:
        out = list(_warnings)
        _warnings.clear()
    return out


def get_connection(host=None, port=None, instance=False) -> BlenderConnection:
    """Shared connection per Blender, reconnecting if the previous socket died; instance=True caches by port."""
    global _connection
    with _lock:
        cached = _others.get(port) if instance else _connection
        if cached is not None:
            return cached
        h, p = resolve_connection(host, port)
        conn = BlenderConnection(host=h, port=p)
        if not conn.connect():
            raise ConnectionError(
                f"Could not connect to Blender at {h}:{p}. Open Blender, enable the "
                "'Draco Blender MCP' addon and click Connect in the Draco MCP sidebar (N panel)."
            )
        _check_addon(conn)
        if instance:
            _others[port] = conn
        else:
            _connection = conn
        return conn


_STALE = ("Connection closed before receiving any data", "Connection to Blender lost", "Broken pipe",
          "Connection reset", "Not connected to Blender")


def send(command_type: str, params: Dict[str, Any] = None, port: int = None) -> Dict[str, Any]:
    """Send one command (port: another Blender instance). If the cached socket died (Blender restarted, addon
    reconnected), reconnect and try once more, so the first call after a restart doesn't fail."""
    for attempt in (1, 2):
        conn = get_connection(port=port, instance=port is not None)
        try:
            return conn.send_command(command_type, params)
        except Exception as e:
            with _lock:
                conn.disconnect()
                _forget(conn)
            if attempt == 1 and any(m in str(e) for m in _STALE):
                logger.info("Blender connection was stale; reconnecting")
                continue
            raise
