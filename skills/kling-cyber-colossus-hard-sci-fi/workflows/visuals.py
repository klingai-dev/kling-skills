"""Visual copy only. Budgets, evidence and scientific caveats stay in the plan."""
import re

IDS = ("K_REF", "C_REF")
SIZES = dict(macro_wide="超大全景", wide="全景", mid="中景", closeup="近特写", extreme_closeup="大特写")
DIM = dict(wingspan="翼展", length="长", width="宽", height="高", outer_diameter="外径",
           section_width="截面宽", axial_depth="轴深")
LANDMARK = "银色双塔之间架着一座带锈红斜撑的连廊，桥下是三角形换乘广场"
ORBIT = "双层检修平台以橙色舷梯贯通，外侧观测桁架挂有两排白色工作灯"
PENG = [
    ("塔窗的反光逐列熄灭，影线刚触到公共平台。", "左上方翼尖先入画。车流仍在走，塔窗上的亮斑却一列列消失，影线刚好贴住平台外沿。"),
    ("光从观察者脸上退去，目光停在高空。", "棉麻外套的衣领先暗下去，眼中只剩一道细亮的天空。顺着视线轻抬，肩后两塔间露出掠过的腹甲。"),
    ("视线越过街口，连廊被划成明暗两色。", "由栏杆上最后一线反光带出整座桥。锈红斜撑、桥面、下方车流依次变暗，浮尘随直射光消失。影线抵达广场入口。"),
    ("原本错开的目光短暂重合。", "棉麻衣袖与机械左臂擦肩而过，先后停住。褐色斗篷下的人抬起下巴，露出颈鳞。投影留在设备上方，最后才转向天空。四道侧影望向同一处，静留一拍。"),
    ("沿四人的视线重新看见整座城。", "从车顶反光抬向连廊上方，双翼完整入画。翼缘渐次让出塔顶，日光回到玻璃幕墙。最后两秒停稳，远方仍有双翼，近处车流继续。")]
ORBIT_BEATS = [
    "检修车从桁架下经过，第一道亮线沿开口环的外缘展开。",
    "面罩映出橙色检修坞，舷窗后留出另一名工人的剪影。",
    "外环截断日照，明暗交界扫过舷梯，末端白灯仍然清晰。",
    "两人隔着栏杆停下，透过同一扇舷窗望向外环的缺口。",
    "前景维修车驶离，缺口内出现蓝色地球弧线，镜头停住。"]


def configure(plan):
    peng = plan["direction"] == "peng_city_shadow"
    orbital = plan["direction"] == "orbital_megastructure"
    roles = ("只参考巨物轮廓、结构和材质，不继承背景", "只参考场景层级、地标与光向，不固定机位")
    for ref, role in zip(plan["references"], roles):
        ref["responsibility"] = role
    if peng or orbital:
        plan["references"][1]["visual_brief"] = LANDMARK if peng else ORBIT
    cursor = 0
    for i, s in enumerate(plan["shots"]):
        duration = [9, 6, 12, 13, 10][i] if peng else 10
        s.update(start_s=cursor, end_s=cursor+duration, duration_s=duration, route="multi_reference")
        cursor += duration
        s["reference_bindings"] = [dict(id=k, role=r, use=u) for k,r,u in zip(IDS,roles,("structure","scene"))]
        beat, detail = PENG[i] if peng else (s["main_action"], ORBIT_BEATS[i] if orbital else "按用户确认的地标与结构设计运动。")
        s["story_beat"] = beat
        s["prompt"] = "@K_REF @C_REF\n" + detail
        if peng and i == 3:
            s["cameras"] = [
                dict(id="A",shot_size="mid",angle="广场侧面平视",movement="跟随擦肩的衣袖和机械臂",switch_trigger=None),
                dict(id="B",shot_size="wide",angle="低侧位",movement="小幅环绕至四道侧影同框",switch_trigger="脚步停住时")]
            s["multi_camera_note"] = "按停步动作切换，不保证模型切点。"
        if peng:
            s["human_qc_items"].append("核对双塔、红斜撑连廊、左上日照、飞行方向、相邻切点与片头参考图残帧")
        if orbital:
            s["lighting"]["shadow_direction"] = "太阳自左上方直射，遮挡边界向右下移动"
    return plan


def structure(g, anchors):
    dims = "、".join(f"{DIM.get(k,k)}{v:g}米" for k,v in g["dimensions_m"].items())
    return g["label"] + "，" + dims + "，" + "，".join(anchors.values())


def landmark(plan):
    return next((r.get("visual_brief","") for r in plan["references"] if r["id"]=="C_REF"),"")


def image_prompts(plan):
    g = plan["colossi"][0]
    style = next((r.get("visual_brief","") for r in plan["references"] if r["id"]=="K_REF"),"")
    view = {"peng_city_shadow":"从右前下方以四分之三视角仰拍，头朝右，双翼左右舒展，沿中线分清两排引擎，翼尖与尾部留白。",
            "orbital_megastructure":"斜前方看清完整外环和缺口，保留桁架间的负空间，背景为纯净深空。"}.get(plan["direction"],"斜侧面完整展示主体与识别标记，轮廓四周留白。")
    light = plan["lights"][0]["origin"].split("，")[0]
    layers = "、".join(l["label"] for l in plan["city_layers"])
    scene = {"peng_city_shadow":"近处繁荣区玻璃塔楼，远处锈蚀旧区。道路上的小车和行人提供尺度。桥面尚有完整日照，天空留白，不预画翼影。",
             "orbital_megastructure":"近景维修车，透过舷窗可见深空和地球弧线。外景真空无雾，不画环形船坞。"}
    return {"K_REF":"写实硬科幻工业摄影，单一主体，" + structure(g,g["structure_anchors"]) + "。" + (style or view) +
            light + "，暗部铆接与装甲接缝清晰。背景简洁，无建筑、文字、标尺、拼图或多视图。",
            "C_REF":"写实硬科幻环境全景，斜侧视角，大景深。" + layers + "前后层次分明。" +
            (landmark(plan)+"。" if landmark(plan) else "") + scene.get(plan["direction"],"保留用户确认的场景地标与尺度参照。") +
            light + "，保留暗部纹理。画面中没有巨物、标注、文字或拼贴。"}


def prompt_for(plan, shot):
    lines = ["@"+b["id"]+" — "+b["role"] for b in shot["reference_bindings"]]
    detail = re.sub(r"@[A-Za-z][A-Za-z0-9_-]*", "", shot["prompt"]).strip()
    if plan["schema_version"] == "2.0.0":
        detail = detail.split("。按锁定结构呈现巨物")[0]
    lines.append("写实硬科幻，" + shot["scene"] + "。")
    for g in plan["colossi"]:
        if g["id"] in shot["colossus_ids"]:
            if shot["photography"]["shot_size"] in ("closeup","extreme_closeup"):
                lines.append(g["label"]+"只露出局部，保持参考图中的结构比例与材质。")
            else:
                lines.append(structure(g,shot["colossus_state"][g["id"]])+"。")
    if landmark(plan):
        lines.append(landmark(plan)+"。" if shot["photography"]["shot_size"] not in ("closeup","extreme_closeup") else "以肩后可见的场景局部交代背景。")
    if plan["direction"]=="peng_city_shadow":
        lines.append("鲲鹏在约千米高空从左向右平稳滑行，不振翅。")
    if len(shot["group_ids"])>1 or shot["photography"]["shot_size"] in ("closeup","extreme_closeup"):
        for g in plan["groups"]:
            if g["id"] in shot["group_ids"]:
                anchors = [re.sub(r"（虚构.*?）","",a) for a in g["identity_anchors"] if "不宣称" not in a and "名人" not in a]
                lines.append(g["label"]+"，"+"，".join(anchors)+"。")
    cameras = shot["cameras"] if len(shot["cameras"])>1 else [shot["photography"]]
    for cam in cameras:
        lines.append((cam.get("switch_trigger")+"切到" if cam.get("switch_trigger") else "") +
                     SIZES[cam["shot_size"]]+"，"+cam["angle"]+"，"+cam["movement"]+"。")
    action = shot["main_action"].rstrip("。")
    lines.append((action+"。" if action not in detail else "")+detail.rstrip("。")+"。")
    for sc in shot["scale_references"]:
        giant = next(g for g in plan["colossi"] if g["id"]==sc["colossus_id"])
        anchors = {a["id"]:a for a in giant["scale_anchors"]}
        a=anchors[sc["anchor_id"]]
        item="行人" if a["kind"]=="human" else "车辆"
        mid=anchors.get(sc["intermediate_anchor_id"])
        lines.append(f"同框保留可辨的{a['known_size_m']:g}米{item}" + (f"和{mid['known_size_m']:g}米中层平台。" if mid else "作为远处参照。"))
    light=shot["lighting"]
    lines.append(light["shadow_direction"]+"，"+light["edge"]+"。")
    if light["scatter"]=="thin":
        lines.append(light["scatter_cause"]+"。")
    if plan["direction"]=="orbital_megastructure":
        lines.append("真空外景无空气雾。")
    lines.append("保持结构与材质连续，直接从现场画面开始，无拼板、文字或字幕。")
    return "\n".join(lines)+"\n"
