"""team 映射原语测试。"""

import netidsl as nl


def test_team_mapping_apis_world_and_subset():
    nl.init(rank=1, nranks=4)

    assert nl.team_my_pe('WORLD') == 1
    assert nl.team_n_pes('WORLD') == 4
    assert nl.team_pe_mapping('WORLD') == [0, 1, 2, 3]

    team_a = [1, 3]
    team_b = [0, 1, 2]
    assert nl.team_my_pe(team_a) == 0
    assert nl.team_n_pes(team_a) == 2
    # src_team local idx 0 -> global 1 -> dst_team local idx 1
    assert nl.team_translate_pe(team_a, 0, team_b) == 1

