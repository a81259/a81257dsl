"""地址相关原语"""

from __future__ import annotations

from typing import Union

from netidsl.core.buffer import Buffer


def _get_host_context():
    import netidsl as nl
    return nl._host_context


def peer_ptr(addr: Union[int, Buffer], pe: int) -> int:
    """返回目标 PE 上的对等地址（aclshmem_ptr 等价能力）。

    地址语义:
        addr: 对称地址模板（逻辑地址）。
        pe: 目标 owner PE。
        返回值: 可直接用于远端访问/轮询的地址。
    """
    host_ctx = _get_host_context()
    raw_addr = addr.addr if isinstance(addr, Buffer) else addr
    return host_ctx.address_translator.resolve_for_pe(raw_addr, pe)


def _resolve_team_name(team) -> str:
    host_ctx = _get_host_context()
    if isinstance(team, (list, tuple)):
        return "WORLD" if [int(v) for v in team] == list(range(host_ctx.nranks)) else "CUSTOM"
    return host_ctx.team_registry.name(team)


def _resolve_team_members(team) -> list[int]:
    host_ctx = _get_host_context()
    if isinstance(team, (list, tuple)):
        return [int(v) for v in team]
    try:
        return host_ctx.team_registry.members(team)
    except ValueError:
        # 向后兼容: 旧接口允许传任意字符串 team 标签。
        if isinstance(team, str):
            return list(range(host_ctx.nranks))
        raise


def team_my_pe(team=None) -> int:
    host_ctx = _get_host_context()
    members = _resolve_team_members(team)
    if host_ctx.rank not in members:
        return -1
    return members.index(host_ctx.rank)


def team_n_pes(team=None) -> int:
    return len(_resolve_team_members(team))


def team_translate_pe(src_team, src_pe: int, dst_team) -> int:
    src_members = _resolve_team_members(src_team)
    dst_members = _resolve_team_members(dst_team)
    if src_pe < 0 or src_pe >= len(src_members):
        return -1
    global_rank = src_members[src_pe]
    if global_rank not in dst_members:
        return -1
    return dst_members.index(global_rank)


def team_pe_mapping(team=None) -> list[int]:
    return _resolve_team_members(team)
