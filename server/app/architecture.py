from __future__ import annotations

from typing import Dict, List


LAYERS: List[str] = [
    "访问层",
    "应用接入层",
    "核心控制层",
    "AI生产服务层",
    "模型与算力层",
    "数据与基础设施",
    "本地执行层",
]

CORE_PROJECTS: List[Dict[str, str]] = [
    {"key": "guozhi-video-breakdown", "display_name": "guozhi-video-breakdown", "layer": "AI生产服务层", "role": "视频理解、镜头拆解与结构化分析"},
    {"key": "taishang-laojun", "display_name": "taishang-laojun", "layer": "AI生产服务层", "role": "AI文案（选题/改写/合规）"},
    {"key": "voxcpm", "display_name": "VoxCPM2/VoxCPM", "layer": "模型与算力层", "role": "语音生成与声音能力"},
    {"key": "digital-human-workbench", "display_name": "digital-human-workbench", "layer": "AI生产服务层", "role": "数字人工作台与多分镜生产"},
    {"key": "longcat-video", "display_name": "LongCat-Video-Avatar/LongCat-Video", "layer": "模型与算力层", "role": "视频与数字人生成模型"},
    {"key": "clipforge", "display_name": "ClipForge", "layer": "AI生产服务层", "role": "产品视频（商品图→卖点/分镜/毛片）"},
    {"key": "seecut", "display_name": "SeeCut", "layer": "AI生产服务层", "role": "智能精剪与成片处理"},
    {"key": "mdldm-maitian", "display_name": "mdldm-maitian", "layer": "核心控制层", "role": "麦田发布管理（多平台/排期/数据）"},
    {"key": "mdldm-maitian-publisher", "display_name": "mdldm-maitian-publisher", "layer": "本地执行层", "role": "Chrome 发布执行引擎"},
]

_STAGE_NAMES = [
    "用户输入", "链接解析", "视频拆解", "文案生成", "脚本审核", "音频生成", "素材准备", "场景路由",
    "毛片生成", "毛片质检", "智能精剪", "视频渲染", "成片质检", "OSS归档", "人工审片", "发布排期",
    "发布确认", "数据回流", "策略优化",
]

_STAGE_LAYERS = [
    "访问层", "应用接入层", "AI生产服务层", "AI生产服务层", "核心控制层", "AI生产服务层", "数据与基础设施",
    "核心控制层", "模型与算力层", "核心控制层", "AI生产服务层", "本地执行层", "核心控制层", "数据与基础设施",
    "应用接入层", "应用接入层", "核心控制层", "数据与基础设施", "核心控制层",
]

STAGES: List[Dict[str, str]] = [
    {"code": "N%02d" % (index + 1), "name": name, "layer": _STAGE_LAYERS[index]}
    for index, name in enumerate(_STAGE_NAMES)
]

TABLE_NAMES: List[str] = [
    "users", "projects", "videos", "analyses", "assets", "video_assets", "scripts", "renders",
    "authorizations", "workflows", "tasks", "reviews", "accounts", "execution_nodes", "task_logs",
    "cost_records", "publish_jobs", "metrics",
]
