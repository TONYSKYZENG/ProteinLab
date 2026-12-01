"""预设测试床 1：电氧水解催化活性与温/pH/氧化复合耐久测试床."""

TESTBED_META = {
    "name": "电氧水解活性与复合环境耐久测试",
    "description": (
        "在反应室投加 H2O 底物并并行施加升温、微酸 pH 与微量 H2O2 氧化干扰，"
        "验证蛋白不解体、不变形，且生成足量 O2 与 H2。"
    ),
}


def run_testbed(actuator, judge):
    # 1. 在活性口袋附近放置 H2O 底物
    actuator.place_molecule("H2O", dose=25.0, position=(0.0, 0.0, 0.5))

    # 2. 并行施加环境扰动与微量氧化剂冲击
    with actuator.parallel():
        actuator.set_temperature(34.0)
        actuator.set_ph(7.0)
        actuator.place_molecule("H2O2", dose=2.0, position=(2.5, 0.0, 0.0))
        actuator.delay(duration_ns=12.0)

    # 3. 清除残留氧化剂并继续催化演化
    actuator.remove_molecule("H2O2", dose=2.0, position=(2.5, 0.0, 0.0), radius=5.0)
    actuator.delay(duration_ns=10.0)

    # 4. 判定器综合验收 (全部返回 True/False 并回传给引擎)
    alive = not judge.is_disintegrated()
    intact = not judge.is_deformed(rmsd_threshold=2.6)
    o2_ok = judge.has_molecule_concentration("O2", op=">=", target=0.5, match_mode="exact")
    h2_ok = judge.has_molecule_concentration("H2", op=">", target=0.5, match_mode="exact")
    return alive and intact and o2_ok and h2_ok
