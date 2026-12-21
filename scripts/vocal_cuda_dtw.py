"""Optional CUDA acceleration for vocal_phrase.distances and order controls.

64-bit Windows, NVIDIA CUDA Toolkit 12.9 (CUDA_PATH) and NumPy. No PyTorch,
external compiler or helper executable needed. NVRTC compiles the adjacent
kernel in memory. Check available() before selecting this backend. For a
single small batch prefer the CPU reference to avoid CUDA startup costs.
"""
import ctypes as ct
from contextlib import ExitStack, contextmanager
from functools import lru_cache
import os
from pathlib import Path
import sys

import numpy as np

from vocal_phrase import WIDTH, BAND

# Local cost volume <= 56.25 MiB, one launch <= 294,912 warping paths.
_PAIRS, _ORDERS, _THREADS = 4608, 64, 128
_PTR, _INT, _UINT, _SIZE = ct.c_void_p, ct.c_int, ct.c_uint, ct.c_size_t
_STRING, _ADDR = ct.c_char_p, ct.c_uint64


class Unavailable(RuntimeError):
    """No compatible CUDA device, driver or toolkit."""


def _bind(lib, name, *args):
    fn = getattr(lib, name)
    fn.argtypes = args
    fn.restype = _INT
    return fn


def _check(rc, operation):
    if rc:
        raise RuntimeError(f"{operation} failed (status {rc})")


@lru_cache(maxsize=1)
def _driver():
    if sys.platform != "win32" or ct.sizeof(_PTR) != 8:
        raise Unavailable("This backend requires 64-bit Windows")
    if (WIDTH, BAND) != (40, 8):
        raise Unavailable("Reference DTW configuration changed")
    toolkit = Path(os.environ.get("CUDA_PATH", "")) / "bin" / "nvrtc64_120_0.dll"
    if not toolkit.is_absolute() or not toolkit.is_file():
        raise Unavailable("CUDA_PATH must point to the installed CUDA 12 toolkit")
    try:
        # Resolve the driver only in System32. Exclude the current directory.
        d = ct.WinDLL("nvcuda.dll", winmode=0x800)
        with os.add_dll_directory(str(toolkit.parent)):
            rtc = ct.WinDLL(str(toolkit))
        dev, major, minor = _INT(), _INT(), _INT()
        _check(_bind(d, "cuInit", _UINT)(0), "cuInit")
        _check(_bind(d, "cuDeviceGet", _PTR, _INT)(ct.byref(dev), 0), "cuDeviceGet")
        _check(_bind(d, "cuDeviceComputeCapability", _PTR, _PTR, _INT)(
            ct.byref(major), ct.byref(minor), dev), "cuDeviceComputeCapability")
        arch = major.value*10+minor.value
        n = _INT()
        _check(_bind(rtc, "nvrtcGetNumSupportedArchs", _PTR)(ct.byref(n)), "architecture count")
        supported = (_INT * n.value)()
        _check(_bind(rtc, "nvrtcGetSupportedArchs", _PTR)(supported), "architecture list")
        if arch not in supported:
            raise Unavailable(f"NVRTC cannot target sm_{arch}")
        _bind(d, "cuDevicePrimaryCtxRetain", _PTR, _INT)
        _bind(d, "cuDevicePrimaryCtxRelease_v2", _INT)
        _bind(d, "cuCtxPushCurrent_v2", _PTR)
        _bind(d, "cuCtxPopCurrent_v2", _PTR)
        _bind(d, "cuModuleLoadData", _PTR, _PTR)
        _bind(d, "cuModuleUnload", _PTR)
        _bind(d, "cuModuleGetFunction", _PTR, _PTR, _STRING)
        _bind(d, "cuMemAlloc_v2", _PTR, _SIZE)
        _bind(d, "cuMemFree_v2", _ADDR)
        _bind(d, "cuMemcpyHtoD_v2", _ADDR, _PTR, _SIZE)
        _bind(d, "cuMemcpyDtoH_v2", _PTR, _ADDR, _SIZE)
        _bind(d, "cuLaunchKernel", _PTR, *([_UINT]*7), _PTR, _PTR, _PTR)
    except (OSError, AttributeError, RuntimeError) as e:
        raise Unavailable(str(e)) from e
    return d, dev, arch, rtc, toolkit


def available():
    """Probe device and compiler support. Kernel errors remain visible on use."""
    try:
        _driver()
    except Unavailable:
        return False
    return True


@lru_cache(maxsize=1)
def _cubin():
    _, _, arch, rtc, toolkit = _driver()
    src = Path(__file__).with_suffix(".cu").read_bytes()
    prog = _PTR()
    create = _bind(rtc, "nvrtcCreateProgram", _PTR, _STRING, _STRING, _INT, _PTR, _PTR)
    destroy = _bind(rtc, "nvrtcDestroyProgram", _PTR)
    compile_program = _bind(rtc, "nvrtcCompileProgram", _PTR, _INT, _PTR)

    def read(item):
        size = _SIZE()
        get_size = _bind(rtc, "nvrtcGet"+item+"Size", _PTR, _PTR)
        get_data = _bind(rtc, "nvrtcGet"+item, _PTR, _PTR)
        _check(get_size(prog, ct.byref(size)), "size of "+item)
        data = ct.create_string_buffer(size.value)
        _check(get_data(prog, data), "retrieving "+item)
        return data

    opts = (_STRING * 2)(f"--gpu-architecture=sm_{arch}".encode(), b"--fmad=false")
    with os.add_dll_directory(str(toolkit.parent)):
        _check(create(ct.byref(prog), src, b"vocal_cuda_dtw.cu", 0, None, None), "create NVRTC program")
        try:
            if compile_program(prog, len(opts), opts):
                raise RuntimeError(read("ProgramLog").value.decode(errors="replace"))
            return read("CUBIN")
        finally:
            _check(destroy(ct.byref(prog)), "destroy NVRTC program")


@contextmanager
def _session():
    d, dev, _, _, _ = _driver()
    binary = _cubin()
    ctx, module = _PTR(), _PTR()
    with ExitStack() as stack:
        _check(d.cuDevicePrimaryCtxRetain(ct.byref(ctx), dev), "retain primary context")
        stack.callback(d.cuDevicePrimaryCtxRelease_v2, dev)
        _check(d.cuCtxPushCurrent_v2(ctx), "push primary context")
        stack.callback(d.cuCtxPopCurrent_v2, ct.byref(ctx))
        _check(d.cuModuleLoadData(ct.byref(module), binary), "load binary")
        stack.callback(d.cuModuleUnload, module)
        kernels = []
        for name in (b"local_cost", b"warp_cost"):
            fn = _PTR()
            _check(d.cuModuleGetFunction(ct.byref(fn), module, name), name.decode())
            kernels.append(fn)
        yield d, *kernels


def _launch(d, fn, pairs, rows, *args):
    packed = (_PTR * len(args))(*(ct.addressof(x) for x in args))
    grid = (pairs+_THREADS-1)//_THREADS
    _check(d.cuLaunchKernel(fn, grid, rows, 1, _THREADS, 1, 1, 0, None, packed, None),
           "launch DTW kernel")


def _tile(session, query, anchors, orders, out):
    d, local_cost, warp_cost = session
    pairs = len(query)*len(anchors)
    batch = min(len(orders), _ORDERS)
    with ExitStack() as stack:
        def alloc(nbytes):
            ptr = _ADDR()
            _check(d.cuMemAlloc_v2(ct.byref(ptr), nbytes), "allocate GPU buffer")
            stack.callback(d.cuMemFree_v2, ptr)
            return ptr

        def upload(ptr, array):
            _check(d.cuMemcpyHtoD_v2(ptr, array.ctypes.data, array.nbytes), "copy to GPU")

        q, a = alloc(query.nbytes), alloc(anchors.nbytes)
        upload(q, query)
        upload(a, anchors)
        costs = alloc(pairs*WIDTH*WIDTH*8)
        perm, result = alloc(batch*WIDTH*4), alloc(batch*pairs*8)
        _launch(d, local_cost, pairs, WIDTH*WIDTH, q, a, costs,
                _INT(pairs), _INT(len(anchors)), _INT(query.shape[2]))
        buf = np.empty((batch, len(query), len(anchors)), dtype=np.float64)
        for pos in range(0, len(orders), batch):
            selection = orders[pos:pos+batch]
            upload(perm, selection)
            _launch(d, warp_cost, pairs, len(selection), costs, perm, result, _INT(pairs))
            block = buf[:len(selection)]
            _check(d.cuMemcpyDtoH_v2(block.ctypes.data, result, block.nbytes), "copy DTW results")
            out[pos:pos+len(selection)] = block


def permutation_scores(query, anchors, orders):
    """Return float64 [P,Q,A] costs for query[:, orders[p], :] vs anchors.

    Inputs are finite, real [Q,40,D] and [A,40,D] arrays, D=1..64.
    Supply *P* permutations of all 40 indices. Device memory is bounded.
    Host memory includes the full returned tensor, 8*P*Q*A bytes.
    """
    query, anchors, orders = map(np.asarray, (query, anchors, orders))
    if (query.ndim != 3 or anchors.ndim != 3 or query.shape[1:] != anchors.shape[1:]
            or query.shape[1] != WIDTH or not 1 <= query.shape[2] <= 64):
        raise ValueError("Expected compatible 40-frame windows with 1 to 64 dimensions")
    for array in (query, anchors):
        if array.dtype.kind not in "fiu" or not np.isfinite(array).all():
            raise ValueError("Expected finite real inputs")
    if (orders.ndim != 2 or orders.shape[1] != WIDTH or orders.dtype.kind not in "iu"
            or not np.all(np.sort(orders, axis=1) == np.arange(WIDTH))):
        raise ValueError("Expected permutations of the frame indices")
    out = np.empty((len(orders), len(query), len(anchors)), dtype=np.float64)
    if not out.size:
        return out
    query = np.ascontiguousarray(query, dtype=np.float64)
    anchors = np.ascontiguousarray(anchors, dtype=np.float64)
    orders = np.ascontiguousarray(orders, dtype=np.int32)
    with _session() as session:
        na = min(len(anchors), _PAIRS)
        nq = _PAIRS // na
        for i in range(0, len(query), nq):
            for j in range(0, len(anchors), na):
                _tile(session, query[i:i+nq], anchors[j:j+na], orders, out[:, i:i+nq, j:j+na])
    if not np.isfinite(out).all():
        raise FloatingPointError("Non-finite GPU DTW result")
    return out


def distances(query, anchors):
    """Same metric and shape as vocal_phrase.distances for unpermuted frames."""
    return permutation_scores(query, anchors, np.arange(WIDTH)[None, :])[0]


def benchmark(full=False):
    """Compare against the unmodified CPU reference on synthetic features."""
    from itertools import permutations
    from time import perf_counter
    from vocal_phrase import distances as cpu

    rng = np.random.default_rng(124512)
    blocks = np.arange(40).reshape(10, 4)
    orders = np.stack([blocks[list(left) + [4, 5] + list(right)].ravel()
                       for left in permutations(range(4))
                       for right in permutations(range(6, 10))])
    check = range(len(orders)) if full else [0, 1, 63, 64, 65, 125, 234, 319, 438, 511, 574, 575]
    start = perf_counter()
    distances(np.zeros((1, 40, 1)), np.ones((1, 40, 1)))
    print(f"First CUDA call {perf_counter()-start:.4f} s")
    for nq, na in ((139, 10), (52, 87)):
        for d in (1, 24):
            q, a = [rng.normal(size=(n, 40, d)) for n in (nq, na)]
            start = perf_counter()
            scores = permutation_scores(q, a, orders)
            seconds = perf_counter()-start
            start = perf_counter()
            error = max(float(np.abs(cpu(q[:, orders[i]], a) - scores[i]).max()) for i in check)
            print(f"{nq}x{na} D={d} GPU {len(orders)} orders {seconds:.4f} s, "
                  f"CPU validation {len(check)} orders {perf_counter()-start:.4f} s, "
                  f"max absolute error {error:.3g}")
            if not error < 1e-10:
                raise ArithmeticError("Reference comparison failed")


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--benchmark", choices=("sample", "full"), required=True,
                        help="Check 12 or all 576 orders against the CPU. Full takes several minutes.")
    benchmark(parser.parse_args().benchmark == "full")
