"""Rank 级运行时对象 API."""

from contextlib import contextmanager
from typing import List, Optional, Sequence

from netidsl.device.kernel import KernelExecutor
from netidsl.host.context import HostContext


class RankRuntime:
    """每个 rank 独立的运行时封装."""

    def __init__(
        self,
        rank: int,
        nranks: int,
        heap_base: Optional[int] = None,
        p2p_heap_bases: Optional[dict] = None,
        runtime_config: Optional[dict] = None,
    ) -> None:
        if nranks <= 0:
            raise ValueError("nranks must be > 0")
        if rank < 0 or rank >= nranks:
            raise ValueError(f"rank must satisfy 0 <= rank < nranks, got rank={rank}, nranks={nranks}")

        self.host_ctx = HostContext(
            rank=rank,
            nranks=nranks,
            heap_base=heap_base,
            p2p_heap_bases=p2p_heap_bases,
            runtime_config=runtime_config if isinstance(runtime_config, dict) else {},
        )

    @property
    def rank(self) -> int:
        return self.host_ctx.rank

    @contextmanager
    def _activated_host_context(self):
        # primitives 通过 netidsl._host_context 访问 host 侧状态, 运行时临时切换后必须恢复.
        import netidsl as nl

        previous_host_context = getattr(nl, "_host_context", None)
        nl._host_context = self.host_ctx
        try:
            yield
        finally:
            nl._host_context = previous_host_context

    def malloc(self, size: int, name: Optional[str] = None):
        return self.host_ctx.malloc(size, name=name)

    def launch_kernel(self, kernel_func, args: Sequence, aiv_num: int = 1) -> List:
        with self._activated_host_context():
            operations = KernelExecutor(kernel_func, tuple(args), aiv_num, self.host_ctx).execute()
            self.host_ctx.kernels.append(operations)
            return operations

    def generate(self, output_path: str) -> None:
        if not self.host_ctx.kernels:
            return

        with self._activated_host_context():
            from netidsl.codegen.pb_serializer import serialize_trace
            import netidsl as nl

            all_operations: List = []
            for kernel_ops in self.host_ctx.kernels:
                all_operations.extend(kernel_ops)

            base, ext = nl._split_output_path(output_path)
            pb_path = output_path if ext == '.pb' else f"{base}.pb"

            serialize_trace(all_operations, self.host_ctx, pb_path)
            nl._generate_readable_from_pb(pb_path, output_path)

    def finalize(self) -> None:
        import netidsl as nl

        if getattr(nl, "_host_context", None) is self.host_ctx:
            nl._host_context = None


def create_runtime(
    rank: int,
    nranks: int,
    heap_base: Optional[int] = None,
    p2p_heap_bases: Optional[dict] = None,
    runtime_config: Optional[dict] = None,
) -> RankRuntime:
    return RankRuntime(
        rank=rank,
        nranks=nranks,
        heap_base=heap_base,
        p2p_heap_bases=p2p_heap_bases,
        runtime_config=runtime_config,
    )
