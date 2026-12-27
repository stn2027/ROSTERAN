"""Guard tests: no write command may ever reach a device. No network needed."""
import pytest
from zk import const

from app.zkreadonly import ALLOWED_COMMANDS, ReadOnlyDevice, WriteBlocked

WRITE_COMMANDS = {
    "CMD_SET_TIME": const.CMD_SET_TIME,
    "CMD_DELETE_USER": const.CMD_DELETE_USER,
    "CMD_USER_WRQ": const.CMD_USER_WRQ,
    "CMD_CLEAR_DATA": const.CMD_CLEAR_DATA,
    "CMD_CLEAR_ATTLOG": const.CMD_CLEAR_ATTLOG,
    "CMD_RESTART": const.CMD_RESTART,
    "CMD_POWEROFF": const.CMD_POWEROFF,
    "CMD_OPTIONS_WRQ": const.CMD_OPTIONS_WRQ,
    "CMD_UNLOCK": const.CMD_UNLOCK,
    "CMD_STARTENROLL": const.CMD_STARTENROLL,
    "CMD_DISABLEDEVICE": const.CMD_DISABLEDEVICE,
    "CMD_ENABLEDEVICE": const.CMD_ENABLEDEVICE,
    "CMD_REFRESHDATA": const.CMD_REFRESHDATA,
    "CMD_WRITE_LCD": const.CMD_WRITE_LCD,
    "CMD_CLEAR_ADMIN": const.CMD_CLEAR_ADMIN,
    "CMD_DELETE_USERTEMP": const.CMD_DELETE_USERTEMP,
    "CMD_REG_EVENT": const.CMD_REG_EVENT,
    "CMD_TESTVOICE": const.CMD_TESTVOICE,
    "CMD_ACK_OK": const.CMD_ACK_OK,
}


@pytest.mark.parametrize("name,code", WRITE_COMMANDS.items())
def test_write_commands_not_whitelisted(name, code):
    assert code not in ALLOWED_COMMANDS, name


@pytest.mark.parametrize("method", ["set_time", "clear_attendance", "clear_data", "restart", "poweroff",
                                    "disable_device", "enable_device", "refresh_data", "unlock", "test_voice"])
def test_write_methods_blocked_before_network(method):
    dev = ReadOnlyDevice("192.0.2.1", timeout=1)  # TEST-NET-1, never contacted
    zk = dev._ReadOnlyDevice__zk
    zk.is_connect = True  # pretend connected so pyzk reaches packet building
    args = {"set_time": (__import__("datetime").datetime.now(),)}.get(method, ())
    with pytest.raises(WriteBlocked):
        getattr(zk, method)(*args)


def test_user_write_blocked():
    dev = ReadOnlyDevice("192.0.2.1", timeout=1)
    zk = dev._ReadOnlyDevice__zk
    zk.is_connect = True
    with pytest.raises(WriteBlocked):
        zk.delete_user(uid=1)


def test_public_api_is_read_only():
    public = {n for n in dir(ReadOnlyDevice) if not n.startswith("_")}
    assert public == {"info", "users", "attendance", "templates"}


def _guarded_header(dev):
    return dev._ReadOnlyDevice__zk._ZK__create_header


@pytest.mark.parametrize("inner", [const.CMD_DB_RRQ, const.CMD_USERTEMP_RRQ, const.CMD_ATTLOG_RRQ])
def test_buffer_reads_allowed(inner):
    import struct
    dev = ReadOnlyDevice("192.0.2.1", timeout=1)
    _guarded_header(dev)(1503, struct.pack("<bhii", 1, inner, 0, 0), 0, 0)  # no raise


@pytest.mark.parametrize("inner", [const.CMD_USER_WRQ, const.CMD_DELETE_USER, const.CMD_CLEAR_DATA, 0, 1500])
def test_buffer_with_other_inner_command_blocked(inner):
    import struct
    dev = ReadOnlyDevice("192.0.2.1", timeout=1)
    with pytest.raises(WriteBlocked):
        _guarded_header(dev)(1503, struct.pack("<bhii", 1, inner, 0, 0), 0, 0)
