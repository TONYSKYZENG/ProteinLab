"""预设测试床 2：粒子源 + 伽马射线源双场辐照耐受测试床."""

TESTBED_META = {
    "name": "双场强辐照抗碳化耐受测试",
    "description": (
        "使用 parallel 并行块同时开启质子束粒子源与 511 keV 伽马射线源照射，"
        "随后清除自由基并判定蛋白是否发生解体或严重构象变形。"
    ),
}


def run_testbed(actuator, judge):
    actuator.set_temperature(24.0)
    actuator.set_ph(7.3)
    actuator.place_molecule("H2O", dose=15.0, position=(0.0, 0.0, 0.0))

    # 并行双场辐照：质子粒子源 + 511 keV 伽马射线源同时轰击
    with actuator.parallel():
        actuator.particle_source(
            particle="proton", dose=18.0, duration_ns=8.0, energy_kev=200.0, position=(0.0, 0.0, 0.0)
        )
        actuator.ray_source(
            ray_type="gamma", dose=20.0, duration_ns=8.0, energy_kev=511.0, position=(0.0, 0.0, 0.0)
        )

    # 清除水辐解产生的 OH 自由基并静置恢复
    actuator.remove_molecule("OH_radical", dose=None, position=(0.0, 0.0, 0.0), radius=12.0)
    actuator.delay(duration_ns=6.0)

    # 判定：必须未解体、未显著变形，且残余 OH_radical 浓度 <= 0.2
    alive = not judge.is_disintegrated()
    intact = not judge.is_deformed(rmsd_threshold=2.8)
    clean = judge.has_molecule_concentration("OH_radical", op="<=", target=0.2, match_mode="exact")
    return alive and intact and clean
