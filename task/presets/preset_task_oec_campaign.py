"""预设任务 1：仿生放氧催化剂多周期研发任务（无放射性锕系约束）."""

TASK_META = {
    "name": "任务一：绿色电氧水解催化剂多周期验收",
    "description": (
        "禁用 Th/U 放射性元素，限制最多 5 个合成批次；"
        "包含两个自由交互-Testbed 周期：第 1 周期验证水解放氧活性与环境耐久，"
        "第 2 周期验证双场强辐照抗碳化能力。"
    ),
    "scenario_id": "hydrolysis",
    "starter_template": "hydrolysis",
}

# 1. 本任务的物料与资源约束
MATERIAL_CONSTRAINTS = {
    "max_batches": 5,
    "aliquots_per_batch": 5,
    "allowed_elements": ["Mn", "Ca", "O", "Fe", "S", "N", "Os", "Ir", "W", "Ru", "Zn"],
    "forbidden_elements": ["Th", "U", "Pu"],
    "max_domains": 4,
    "max_clusters": 2,
    "max_sequence_length": 220,
    "max_particle_dose": 80.0,
    "max_ray_dose": 80.0,
}


# 2. 初始环境状态（统一调用 core.lab_ops 库函数）
def setup_initial_conditions(ops):
    ops.set_temperature(28.0)
    ops.set_ph(7.4)
    ops.place_molecule("H2O", dose=20.0, position=(0.0, 0.0, 0.5))
    ops.delay(duration_ns=5.0)


# 3. 多周期自由交互 -> Testbed 序列（每个周期指定独立 Testbed）
CYCLES = [
    {
        "name": "周期 1：电氧水解活性与复合耐久初筛",
        "testbed": "preset::preset_hydrolysis_stress.py",
    },
    {
        "name": "周期 2：双场强辐照抗碳化终审",
        "testbed": "preset::preset_radiation_endurance.py",
    },
]
