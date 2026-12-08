"""Generate restrictive Linux x86_64 seccomp BPF for offline local inference.

Use `setpriv --no-new-privs --seccomp-filter filter.bpf python ...`. The process
must not receive inherited network descriptors (normal CLI with local input,
stdout/stderr to files). The filter blocks socket creation/connect/listen/accept
and asynchronous IO paths; descendants inherit it. Does not isolate filesystem.
"""
import platform
import struct
import sys
from pathlib import Path

if sys.platform != 'linux' or platform.machine() != 'x86_64':
    raise SystemExit('This filter is for Linux x86_64 only')
# See /usr/include/x86_64-linux-gnu/asm/unistd_64.h
denied = (41,42,43,44,45,46,47,49,50,53,288,299,307,425)
fail=(0x06,0,0,0x50001)  # SECCOMP_RET_ERRNO | EPERM
ok=(0x06,0,0,0x7fff0000)
program=[
    (0x20,0,0,4),  # seccomp_data.arch
    (0x15,1,0,0xc000003e),  # AUDIT_ARCH_X86_64
    fail,
    (0x20,0,0,0),  # seccomp_data.nr
    (0x45,0,1,0x40000000),  # x32 compat syscall bit
    fail,
]
for nr in denied:
    program.extend([(0x15,0,1,nr),fail])
program.append(ok)
Path(sys.argv[1]).write_bytes(b''.join(struct.pack('=HBBI',*row) for row in program))
