"""预设任务 2：太赫兹锁相双级镊飞米级 p-p 聚变多周期极限验收任务."""

TASK_META = {
    "name": "任务二：太赫兹双级镊 p-p 聚变三阶段极限挑战",
    "description": (
        "开放 Os/Ir/W 与 Th/Lu/Gd 镧锕重核物料，初始处于低温 18°C 并行太赫兹预激发环境；"
        "包含两个连续周期：第 1 周期通过双场强辐照装甲测试，第 2 周期通过飞米级 p-p 聚变氘产物验收。"
    ),
    "scenario_id": "pp_fusion",
    "starter_template": "pp_fusion",
}

# 1. 本任务的物料与资源约束
MATERIAL_CONSTRAINTS = {
    "max_batches": 6,
    "aliquots_per_batch": 5,
    "allowed_elements": ["Os", "Ir", "W", "Th", "Lu", "Gd", "U", "Mn", "Ca", "O", "S"],
    "forbidden_elements": [],
    "max_domains": 5,
    "max_clusters": 3,
    "max_sequence_length": 250,
    "max_particle_dose": 120.0,
    "max_ray_dose": 120.0,
}


# 2. 初始环境状态（统一调用 core.lab_ops，含并行预激发）
def setup_initial_conditions(ops):
    ops.place_molecule("H2O", dose=25.0, position=(0.0, 0.0, 0.4))
    with ops.parallel():
        ops.set_temperature(18.0)
        ops.set_ph(7.2)
        ops.ray_source(ray_type="thz", dose=8.0, duration_ns=4.0, energy_kev=0.02, position=(0.0, 0.0, 0.0))


# 3. 多周期自由交互 -> Testbed 序列
CYCLES = [
    {
        "name": "周期 1：双场强辐照装甲耐受测试",
        "testbed": "preset::preset_radiation_endurance.py",
    },
    {
        "name": "周期 2：飞米级 p-p 聚变产物综合验收",
        "testbed": "preset::preset_pp_fusion_verify.py",
    },
]
