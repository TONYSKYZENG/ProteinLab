"""预设测试床 3：飞米级 p-p 聚变氘/氦产物与抗变性综合验收测试床."""

TESTBED_META = {
    "name": "飞米级 p-p 聚变综合验收测试床",
    "description": (
        "向反应室投加 H2O 并并行施加太赫兹激励、低温稳态控制与外部伽马背景干扰，"
        "使用模糊匹配与精确匹配联合验收氘同位素产物 (HD/D2) 及结构完整性。"
    ),
}


def run_testbed(actuator, judge):
    actuator.place_molecule("H2O", dose=20.0, position=(0.0, 0.0, 0.4))

    # 并行低温稳定 + 太赫兹激励 + 温和伽马背景测试抗辐照能力
    with actuator.parallel():
        actuator.set_temperature(18.0)
        actuator.set_ph(7.2)
        actuator.ray_source(ray_type="thz", dose=12.0, duration_ns=15.0, energy_kev=0.02, position=(0.0, 0.0, 0.0))
        actuator.ray_source(ray_type="gamma", dose=10.0, duration_ns=15.0, energy_kev=511.0, position=(0.0, 0.0, 1.0))

    actuator.delay(duration_ns=15.0)

    # 综合验收：不解体 + 不变形 + 精确检测到 HD + 模糊相似度匹配氘/氢同位素产物
    alive = not judge.is_disintegrated()
    intact = not judge.is_deformed(rmsd_threshold=2.5)
    hd_exact = judge.has_molecule_concentration("HD", op=">=", target=0.25, match_mode="exact")
    deuterium_fuzzy = judge.has_molecule_concentration(
        "D2", op=">", target=0.30, match_mode="fuzzy", similarity_threshold=0.75
    )
    return alive and intact and hd_exact and deuterium_fuzzy
