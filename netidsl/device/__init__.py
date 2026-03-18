"""Device 端 API"""

from netidsl.device.kernel import kernel
from netidsl.device.intrinsics import get_aiv_idx, get_aiv_num, my_pe, n_pes
from netidsl.device.primitives.rma import (
    put, get, put_nbi, get_nbi, putmem_signal, putmem_signal_nbi, quiet,
    sdma_put_nbi, sdma_get_nbi, sdma_quiet,
    roce_put_nbi, roce_get_nbi, handle_wait,
)
from netidsl.device.primitives.sync import (
    barrier_core, barrier_all, barrier,
    fence, pipe_barrier, sync_all, sync, cross_core_set_flag, cross_core_wait_flag, cross_rank_sync
)
from netidsl.device.primitives.signal import signal_set, signal_add, signal_fetch, signal_wait_until
from netidsl.device.primitives.wait_test import (
    wait_until, test,
)
from netidsl.device.primitives.address import (
    peer_ptr, team_my_pe, team_n_pes, team_translate_pe, team_pe_mapping
)
from netidsl.device.primitives.memory_scalar import (
    gm_store, gm_load, cache_line_invalidate,
    int_p, int_g, long_p, long_g, float_p, float_g,
)
from netidsl.device.primitives.compute_trace import compute_stage

__all__ = [
    'kernel',
    'get_aiv_idx', 'get_aiv_num', 'my_pe', 'n_pes',
    'put', 'get', 'put_nbi', 'get_nbi', 'putmem_signal', 'putmem_signal_nbi', 'quiet',
    'sdma_put_nbi', 'sdma_get_nbi', 'sdma_quiet',
    'roce_put_nbi', 'roce_get_nbi', 'handle_wait',
    'barrier_core', 'barrier_all', 'barrier',
    'fence', 'pipe_barrier', 'sync_all', 'sync',
    'cross_core_set_flag', 'cross_core_wait_flag',
    'signal_set', 'signal_add', 'signal_fetch', 'signal_wait_until',
    'wait_until', 'test',
    'peer_ptr', 'team_my_pe', 'team_n_pes', 'team_translate_pe', 'team_pe_mapping',
    'gm_store', 'gm_load', 'cache_line_invalidate',
    'int_p', 'int_g', 'long_p', 'long_g', 'float_p', 'float_g',
    'cross_rank_sync',
    'compute_stage',
]
