# Modified 2026-12-29 for kling-cyber-colossus-hard-sci-fi 2.1.0: bounded original creative directions.
"""Three bounded, editable creative directions. All are unapproved proposed settings."""
import copy


def make_plan(direction):
    if direction == "peng_city_shadow":
        title = "阴影共同体"
        timeline = "3025年之后（示例虚构设定，用户可改）"
        summary = "机械鲲鹏的阴影跨越城市繁荣、过渡与废弃地带；不同群体在同一光影边界抬头。宏观文明切片，不转向私人室内故事。"
        giant = {"id": "K01", "label": "机械鲲鹏", "dimensions_m": {"wingspan": 518, "length": 322, "height": 78},
            "structure_anchors": {"silhouette": "双翼机械鸟轮廓，腹部前窄后宽", "engines": "腹部12组引擎，左右各6组", "armor": "蓝灰分层鳞片装甲，翼根固定一道暖金检修线"},
            "source_ids": ["DESIGN"]}
        layer_defs = [("L01", "地面交通层", 0, 12), ("L02", "中层连廊与居住层", 12, 150), ("L03", "高层平台与塔楼", 150, 800)]
        group_defs = [("G01", "原始人类", ["无身体改造", "棉麻外套，真实皮肤纹理"]),
            ("G02", "赛博人类", ["左臂模块化金属关节", "深灰工业服，接缝稳定"]),
            ("G03", "基因融合者", ["颈侧细鳞纹（虚构生物改造）", "褐色斗篷"]),
            ("G04", "数字意识投影", ["建筑投影设备呈现的人形残影（虚构）", "非实体，不宣称上传意识已获证实"])]
        dimension_claim = "机械鲲鹏翼展518米、体长322米、高78米、12组腹部引擎，示例稳定高度900–1100米。"
        limit = "尺寸与悬停是故事设定；未计算质量、推力、能量与散热，不能声称现有技术可行。"
        main = ["鲲鹏前翼影带缓慢进入城市", "地面观察者抬起眼睛", "阴影边界越过过渡区连廊", "人群在影线前停下，投影与他们一同仰望", "鲲鹏向天际横移露出完整城市"]
        scenes = ["繁荣区上空，废弃区位于远景", "过渡区路口，鲲鹏腹部轮廓仍在天空", "地面到高层的连续空间，繁荣与废弃并列", "过渡区开放广场，四类群体共用交通层", "广场边缘，城市天际线与鲲鹏同框"]
        gap = 900
    elif direction == "orbital_megastructure":
        title = "晨线检修"
        timeline = "2150年近地轨道（独立虚构时间线）"
        summary = "轨道维修栖居带迎来日照，外侧巨型环形船坞以结构遮挡暴露公共检修通道。不是鲲鹏世界的换名版本。"
        giant = {"id": "K01", "label": "开口环形轨道船坞", "dimensions_m": {"outer_diameter": 1200, "section_width": 90, "axial_depth": 180},
            "structure_anchors": {"silhouette": "带单一缺口的环形船坞，不出现鸟翼", "ribs": "六条径向桁架连接两圈外环", "dock": "缺口顺时针侧一座橙色检修坞，另一侧为双白灯"}, "source_ids": ["DESIGN"]}
        layer_defs = [("L01", "内部维修街与交通层", 0, 15), ("L02", "检修栖居平台", 15, 80), ("L03", "外侧观测桁架", 80, 280)]
        group_defs = [("G01", "轨道维修人员", ["白灰加压服，胸前橙条", "脸部不需固定名人形象"]),
            ("G02", "货运通道值守者", ["深蓝工作服", "右肩安全灯"])]
        dimension_claim = "开口环形船坞外径1200米、截面宽90米、轴向深180米；结构为六条径向桁架与双外环。"
        limit = "尺度是独立设定；轨道、人工重力、结构荷载与航行能力均未推导。外部真空没有空气雾或可传播的外部轰鸣。"
        main = ["日照边界沿船坞外环推进", "检修员透过舷窗抬眼", "遮光边界越过栖居平台", "两类人员沿检修街同时停步", "船坞缺口露出远处地球弧线"]
        scenes = ["船坞外侧，栖居带与维修车同框", "有空气的舷窗内，外侧船坞与远处检修车可见", "外部桁架跨越三个功能层，真空环境", "有空气的开放检修街，舷窗保留巨构背景", "外侧观测桁架，船坞与地球弧线的宏观关系"]
        gap = 280
    elif direction == "user_colossus":
        title = "用户巨物参考待锁定"
        timeline = "待用户提供或确认"
        summary = "用户自带巨物的轮廓、尺寸、材质及城市关系优先；本模板240米重载舰只是可替换占位设定，不据此上传或生成。"
        giant = {"id": "K01", "label": "用户巨物（临时重载舰占位）", "dimensions_m": {"length": 240, "width": 60, "height": 45},
            "structure_anchors": {"silhouette": "待按用户参考锁定；临时长方形船体", "modules": "待按用户参考锁定；临时船体两侧各三段货仓", "mark": "待按用户参考锁定；临时右舷单条白色识别线"}, "source_ids": ["DESIGN"]}
        layer_defs = [("L01", "待确认地面层", 0, 10), ("L02", "待确认中层通道", 10, 100), ("L03", "待确认城市天际层", 100, 600)]
        group_defs = [("G01", "用户角色占位", ["待确认外观，不捏造用户身份", "无真实角色文件"])]
        dimension_claim = "临时重载舰长240米、宽60米、高45米，仅用于可编辑分镜占位；用户确认前不属于项目已确认事实。"
        limit = "需用户真实授权参考及可确认尺寸；未定义的推进/飞行机制不推测为科学事实。"
        main = ["巨物轮廓进入用户城市天际", "观察者抬头辨认巨物", "巨物遮影越过城市中层通道", "观察者停步看向主结构标记", "巨物与完整城市重新同框"]
        scenes = ["用户城市天际（待确认）", "用户开放街道（待确认），天空保留巨物", "用户中层通道（待确认）", "用户开放广场（待确认）", "用户城市和巨物的宏观回归（待确认）"]
        gap = 600
    else:
        raise ValueError("Unknown direction")

    giant["scale_anchors"] = [{"id": "HUMAN", "kind": "human", "known_size_m": 1.75, "source_ids": ["DESIGN"]},
        {"id": "VEHICLE", "kind": "vehicle", "known_size_m": 4.5, "source_ids": ["DESIGN"]},
        {"id": "MID_BUILDING", "kind": "platform", "known_size_m": 80, "source_ids": ["DESIGN"]}]
    layers = [{"id": a, "label": b, "min_z_m": c, "max_z_m": d, "source_ids": ["DESIGN"]} for a, b, c, d in layer_defs]
    groups = [{"id": a, "label": b, "identity_anchors": c, "source_ids": ["DESIGN"]} for a, b, c in group_defs]
    states = ["宏观空间尚未被阴影覆盖", "遮光边界进入公共空间", "观察者已抬头看向巨物", "中层空间已被遮影越过", "群体停步共享同一视线", "宏观城市与巨物关系重新完整可见"]
    if direction=="peng_city_shadow":
        states=["日光照亮塔楼与车流","翼影触到平台外沿","观察者的目光停在双塔间","影线越过连廊抵达广场入口","四道侧影同时仰望","塔顶重新见光，双翼仍在远方"]
    elif direction=="orbital_megastructure":
        states=["外环尚在暗处","亮线抵达舷窗","检修员望向外环","舷梯落入阴影","检修街上两人停步","缺口中露出地球弧线"]
    sizes = ["macro_wide", "closeup", "wide", "wide", "macro_wide"]
    angles = ["高侧位俯角50度", "侧面低仰角，保留开放天空", "侧逆光斜轴20度", "低侧位弧线观察", "低位仰角向城市高层回望"]
    moves = ["缓慢侧向平移带轻微呼吸感", "克制手持，随抬眼小幅抬轴", "沿光影边界短距离侧移", "围绕群体小幅弧线移动", "低位弧线上升，保持巨物与城市共同入画"]
    shots = []
    for i in range(5):
        sid = f"S{i+1:02d}"
        scatter = "thin" if direction != "orbital_megastructure" and i == 2 else "none"
        shot = {"id": sid, "title": ["宏观揭示", "压抑反应", "光影切割与宏观回归", "共同视线", "宏观收束"][i], "version": 1,
            "start_s": i * 10, "duration_s": 10, "end_s": (i + 1) * 10, "scene": scenes[i],
            "story_beat": main[i], "start_state": states[i], "end_state": states[i+1],
            "main_action": main[i], "continuity_note": None, "world_fact_ids": ["F_DIM", "F_SHADOW", "F_WORLD"],
            "group_ids": [g["id"] for g in groups] if i == 3 else ["G01"],
            "city_layer_ids": [l["id"] for l in layers],
            "city_state": {l["id"]: {k: l[k] for k in ("label", "min_z_m", "max_z_m")} for l in layers},
            "colossus_ids": ["K01"], "colossus_state": {"K01": copy.deepcopy(giant["structure_anchors"])}, "declared_changes": [],
            "photography": {"shot_size": sizes[i], "angle": angles[i], "movement": moves[i],
                "optical_intent": "大景深与自然透视；f/11、35–50毫米只是风格意图，不是API精确参数；不过度虚化，不用纯黑纯白吞没结构。"},
            "emotion": {"from": ["陌生", "压抑", "敬畏", "疏离", "沉思"][i], "to": ["压抑", "敬畏", "沉思", "短暂共感", "开放余韵"][i],
                "mapping": "空间层级和小幅手持呼吸感服务情绪，不为炫技连续晃动；尺度始终由同画幅参照支撑。"},
            "lighting": {"light_ids": ["SUN"], "shadow_direction": "左上方太阳直射，影带朝右下推进", "edge": "硬边保留局部半影，亮暗均保留纹理",
                "scatter": scatter, "scatter_cause": "城市空气中的稀薄尘粒，只在日照束附近显露" if scatter == "thin" else None},
            "vertical_span": i in (0, 2, 4),
            "scale_references": [{"colossus_id": "K01", "anchor_id": "HUMAN" if i in (1, 3) else "VEHICLE", "target_area_pct": 1,
                "in_same_frame": True, "intermediate_anchor_id": "MID_BUILDING" if i in (0, 2, 4) else None, "vertical_gap_m": gap if i in (0, 2, 4) else 0}],
            "cameras": [{"id": "A", "shot_size": sizes[i], "angle": angles[i], "movement": moves[i], "switch_trigger": None}], "multi_camera_note": None,
            "route": "multi_reference", "frame_inputs": {"first_id": None, "last_id": None}, "reference_bindings": [],
            "prompt": main[i],
            "sound_intent": {"ambience": "内景仅建议设备低频与衣料细响；外部真空不设计可传播的空气声。" if direction == "orbital_megastructure" else "建议合法环境声表现城市交通和巨大结构的低频存在感；当前无音轨。",
                "music": "可选合法用户配乐，克制低频60–90 BPM只是剪辑建议，不要求生成音乐。", "narration_text": "", "tts_voice_id": None,
                "provided_audio_ids": [], "handling": "undecided"},
            "human_qc_items": ["同画幅人或车辆目标0.5%–2%是否可辨", "巨物轮廓与结构锚点是否跨镜稳定", "城市层级与起止状态是否连续", "光源方向、阴影和散射是否相符", "特写后是否回归宏观空间", "情感与运镜是否匹配，声音是否真实复核"],
            "media": {"path": None, "sha256": None, "task_id": None}, "qc": {"status": "not_run", "evidence_path": None, "evidence_sha256": None}}
        shots.append(shot)
    from visuals import configure
    plan = {"schema_version": "2.1.0", "project_id": "colossus_" + direction, "title": title, "direction": direction, "version": 1,
        "spec": {"target_duration_s": 50, "aspect_ratio": "16:9", "delivery_resolution": "1080p", "delivery_fps": 24, "language": "中文", "post_4k_requested": False},
        "sources": [{"id": "DESIGN", "kind": "creative_design", "label": "原创方向模板，不代表用户确认", "locator": "本地workflows/directions.py中的可编辑设定", "confirmed": False},
            {"id": "OPTICS", "kind": "science_reference", "label": "Eugene Hecht, Optics：几何光学与遮挡/阴影", "locator": "教材章节 geometric optics；仅支持一般遮挡关系，不支持本片具体巨物光场推导", "confirmed": False}],
        "world": {"timeline": timeline, "summary": summary, "facts": [
            {"id": "F_DIM", "claim": dimension_claim, "classification": "fictional", "source_ids": ["DESIGN"], "confirmed": False, "limitation": limit},
            {"id": "F_SHADOW", "claim": "不透明结构会遮挡直射光；阴影方向须与明确光源位置相对应。", "classification": "known", "source_ids": ["OPTICS"], "confirmed": False,
                "limitation": "只用于一般视觉一致性；具体半影、装甲缝隙投影宽度与雾散射需几何/介质参数，不能直接由缝隙宽度推得。"},
            {"id": "F_WORLD", "claim": summary, "classification": "fictional", "source_ids": ["DESIGN"], "confirmed": False,
                "limitation": "群体、城市与机械技术均为示例世界观，用户设定优先；数字意识/改造比例等不属于已证实科学。"}]},
        "colossi": [giant], "city_layers": layers, "groups": groups,
        "lights": [{"id": "SUN", "type": "sun", "origin": "画面左上方太阳直射，遮挡来自已定义巨物结构", "direction": "左上到右下", "parent_light_id": None, "source_ids": ["DESIGN"]}],
        "references": [{"id": "K_REF", "local_path": None, "responsibility": "待提供巨物结构/轮廓参考，不作为已存在图像", "availability": "placeholder"},
            {"id": "C_REF", "local_path": None, "responsibility": "待提供城市层级/主光关系参考，不作为已存在图像", "availability": "placeholder"}],
        "audio_assets": [], "shots": shots, "recommendation": {"pilot_shot_id": "S01", "status": "not_offered",
            "verification_points": ["巨物尺度参照可辨", "三项结构锚点稳定", "物理光源与城市层级明确"],
            "next_action": "仅建议一次代表性主镜小样；获明确制作及付费授权后由执行层实施。小样通过再继续同一短片；拒绝/忽略/只查单停止推荐。"}, "revision_history": []}

    return configure(plan)
