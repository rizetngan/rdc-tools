"""One connection-status model for the running device and cached inventory.

Local signals are scoped to one managed process generation and device; an
unchanged cached `offline` sample is never evidence of repeated failure.
"""
from datetime import datetime, timezone, timedelta
import re

DEVICE_MAX_AGE = 120


def official_device_state(snapshot, email, did, now=None, max_age=DEVICE_MAX_AGE):
    if (not email or not did or snapshot.get('official_ok') is not True or
            str(snapshot.get('account_email') or snapshot.get('account') or '').casefold() != email.casefold() or
            snapshot.get('stale') or snapshot.get('device_inventory_stale')):
        return None, ''
    stamp = snapshot.get('device_status_fetched_at')
    if not isinstance(stamp, str): return None, ''
    try:
        dt = datetime.fromisoformat(stamp.replace('Z', '+00:00'))
        if dt.tzinfo is None: return None, ''
        age = ((now or datetime.now(timezone.utc)) - dt).total_seconds()
        if age < -10 or age > max_age: return None, ''
    except (ValueError, TypeError): return None, ''
    state = (snapshot.get('device_status') or {}).get(str(did).lower())
    return (state, stamp) if state in ('online', 'offline') else (None, '')


class LogClock:
    """Resolve 0.3.9's [HH:MM:SS] log prefix relative to process creation.
    Advance a date only on a substantial midnight crossover. Never replace
    an older readiness timestamp with the timestamp of an unrelated new line.
    """
    def __init__(self, created):
        self.last = datetime.fromtimestamp(created).astimezone()

    def stamp(self, line, fallback):
        match = re.match(r"^\[(\d{2}):(\d{2}):(\d{2})\]\s*", line)
        if not match: return fallback
        try:
            h,m,s = map(int, match.groups())
            point = self.last.replace(hour=h,minute=m,second=s,microsecond=0)
            if self.last-point > timedelta(hours=12): point += timedelta(days=1)
            if point-self.last > timedelta(hours=23): return fallback
            if point > self.last: self.last = point
            return point.isoformat(timespec="seconds")
        except ValueError:
            return fallback


class LogHealth:
    """Reducer for the pinned official 0.3.9 remote-client event grammar.

    Do not search free text for words like `offline`: upstream emits them in
    informational messages and in help. `Device ready` is produced after the
    remote channel joins and the official device row status write succeeds.
    """
    def __init__(self):
        self.device = ''
        self.phase = 'starting'
        self.ready_at = ''
        self.ever_ready = False
        self.channel = ''
        self.executor_ok = None
        self.exit_code = None

    def feed(self, line, stamp=''):
        line = re.sub(r'\x1b\[[0-9;]*[A-Za-z]', '', line).strip()
        line = re.sub(r'^\[\d{2}:\d{2}:\d{2}\]\s*', '', line)
        # Bootstrap emits fixed markers, no account/token or process command.
        if line == '[RDC Tools] preparing official client': self.phase = 'preparing'; return
        if line == '[RDC Tools] launching official client': self.phase = 'starting'; return
        if m := re.fullmatch(r'\[RDC Tools\] client exit (-?\d+)', line):
            self.phase = 'failed'; self.exit_code = int(m.group(1)); return
        if m := re.fullmatch(r'(?:✅\s*)?Device ready\s*\(device\s+([^\s)]+)\)', line, re.I):
            self.device = m.group(1).lower(); self.ever_ready = True
            self.channel = 'joined'; self.ready_at = stamp
            self.phase = 'ready' if self.executor_ok is not False else 'reconnecting'; return
        if m := re.search(r'\bchannel state:\s*(\w+)', line, re.I):
            self.channel = m.group(1).lower()
            if self.channel != 'joined': self.phase = 'reconnecting' if self.ever_ready else 'starting'
            return
        if ('Channel subscribed' in line or 'Channel subscription status: SUBSCRIBED' in line):
            self.channel = 'joined'; return  # wait for readiness (not just subscription)
        if ('Local Desktop Commander MCP restarted; device is online again' in line):
            self.executor_ok = True
            if self.ever_ready and self.channel == 'joined': self.phase = 'ready'; self.ready_at = stamp
            return
        if ('Could not restart local Desktop Commander MCP' in line or re.search(r'^Disconnected$', line, re.I)):
            self.executor_ok = False; self.phase = 'reconnecting'; return
        if any(s in line for s in ('Channel error:', 'Channel closed', 'Channel subscription timed out', 'Channel subscription status: CHANNEL_ERROR', 'Channel subscription status: TIMED_OUT', 'Channel subscription status: CLOSED', 'forcing recreate', 'Recreating channel...', 'Realtime channel is not open', 'Channel joined but the device row could not be updated', 'Channel joined but the device row is not ready')):
            self.channel = ''; self.phase = 'reconnecting' if self.ever_ready else 'starting'; return
        if ('This device is now offline for remote calls' in line or 'Device startup failed:' in line or 'Device marked as offline (blocking)' in line):
            self.phase = 'failed'; self.channel = ''; return

    def snapshot(self, did):
        matched = bool(did and self.device == str(did).lower())
        return {'phase': self.phase if matched or self.phase != 'ready' else 'starting',
                'ready': matched and self.phase == 'ready',
                'ever_ready': matched and self.ever_ready,
                'ready_at': self.ready_at if matched else '', 'exit_code': self.exit_code}


class ConnectionState:
    def __init__(self):
        self.key = None
        self.offline_stamps = set()
        self.conflict = False

    def resolve(self, key, own, external, health, official, stamp, desired):
        if self.key != key:
            self.key = key; self.offline_stamps.clear(); self.conflict = False
        if external and not own:
            return 'online' if official == 'online' else 'offline' if official == 'offline' else 'connecting'
        if not own:
            self.offline_stamps.clear(); self.conflict = False
            return 'offline' if desired else 'stopped'
        phase = health.get('phase', 'starting')
        if phase in ('preparing', 'starting'): return 'starting'
        if phase == 'failed': return 'offline'
        if phase == 'reconnecting': return 'reconnecting'
        if not health.get('ready'): return 'connecting'
        # A pre-readiness snapshot cannot contradict the later readiness event.
        if official == 'offline' and stamp:
            try:
                recent = not health.get('ready_at') or datetime.fromisoformat(stamp) >= datetime.fromisoformat(health['ready_at'])
            except (ValueError, TypeError): recent = False
            if recent:
                self.offline_stamps.add(stamp)
                self.conflict = True
                return 'offline' if len(self.offline_stamps) >= 2 else 'reconnecting'
        if official is None and self.conflict:
            # A failed status query is uncertainty, not proof of recovery.
            return 'offline' if len(self.offline_stamps) >= 2 else 'reconnecting'
        self.offline_stamps.clear(); self.conflict = False
        return 'online'
