"""Private entry point. No repository data is consumed before confinement."""
import ctypes as c
import json
import os
import resource
import sys


def confine():
    lib = c.CDLL("libseccomp.so.2")
    lib.seccomp_init.restype = c.c_void_p
    ctx = c.c_void_p(lib.seccomp_init(0x80000000))  # kill process by default
    if not ctx:
        raise RuntimeError
    for name in ("read", "write", "close", "exit", "exit_group", "brk", "mmap", "munmap",
                 "mremap", "mprotect", "futex", "clock_gettime", "rt_sigreturn",
                 "rt_sigaction", "rt_sigprocmask", "getpid", "gettid", "madvise",
                 "lseek", "fstat", "getrandom", "sigaltstack"):
        number = lib.seccomp_syscall_resolve_name(name.encode())
        if number < 0 or lib.seccomp_rule_add(ctx, 0x7fff0000, number, 0):
            raise RuntimeError
    if lib.seccomp_load(ctx):
        raise RuntimeError


def main():
    for key, limit in ((resource.RLIMIT_CORE, 0), (resource.RLIMIT_CPU, 2),
                       (resource.RLIMIT_AS, 256 * 1024**2), (resource.RLIMIT_FSIZE, 2 * 1024**2)):
        resource.setrlimit(key, (limit, limit))
    sys.path.extend([os.path.dirname(__file__), *sys.argv[2:]])
    import structure
    kind = sys.argv[1]
    if kind in structure.GRAMMARS.values():
        structure.parser(kind)
    confine()
    data = sys.stdin.buffer.read(structure.MAX_SOURCE + 1)
    if len(data) > structure.MAX_SOURCE:
        raise ValueError
    result = json.dumps(structure.extract(kind, data)).encode()
    os.write(1, result)
    os._exit(0)


if __name__ == "__main__":
    main()
