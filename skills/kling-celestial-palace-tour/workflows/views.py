"""Eight destinations and ten spatial frames. Each route has one exterior, four sheltered views."""
# name / ordered viewpoints / end motif. The route is named for the destination, not five repeats.
ROUTES = {
    'moon': ('月门星台宫','PJFHM'), 'falls': ('云瀑悬崖宫','CMJHD'),
    'pine': ('巨松观云神殿','JCFHP'), 'jade': ('玉池镜天宫','MPFHW'),
    'hall': ('无限柱廊天宫','JPMHC'), 'garden': ('云海花庭仙宫','CMPHG'),
    'bridge': ('悬岛桥廊宫','PJMHX'), 'peak': ('孤峰观星宫','CGFMH')}
# code: title, space, frame, vista, pursuit, view in English, practical detail, motion, atmospheric cue, movement
VIEWS = {
'P': ('松影入殿','深殿','素柱矩形','横殿巨松','品茶',
    'Between two square lacquer pillars a single monumental pine spans the opening above the clouds. A pinprick of amber light rests inside one growth ring.',
    'two seated tea drinkers, two cups and a bronze kettle on a low table', 'one wrist raises its existing cup a finger width', 'tea steam and needles drift gently', 'creep forward by a hand span'),
'M': ('月满星门','月门内','圆门框景','巨月','对弈',
    'Off axis inside a single circular stone opening, the silver moon fills the aperture, crossed by one hairline pale orbit.',
    'two seated Go players flanking a gridded board, black and white stones on it', 'one hand lowers a single stone onto the board', 'a wisp of mist crosses the sill', 'hold a fixed eye-level view'),
'F': ('听瀑长廊','崖廊','斜向檐口','万丈云瀑','听雨',
    'Under diagonal eaves, a single continuous wall of cloud pours down a sheer cliff behind sparse local eave drips. A faint bronze glint stays suspended in the falling vapor.',
    'one still listener sheltered under the wet eave above a stone drip channel', 'the listener stays seated while a single eave drop falls', 'the cloud curtain falls vertically, spray drifts with the breeze', 'slide slowly to the right beneath the eave'),
'H': ('云尽天台','露台','低栏开敞','云海孤峰','观海',
    'From a cliff terrace with a knee-high jade balustrade under a sliver of eave, an isolated summit rises through low clouds. A motionless bronze meridian rests on its tip.',
    'two standing observers behind the railing facing the summit', 'one head inclines slightly', 'clouds part almost imperceptibly below the summit', 'rise slowly a few centimeters without tilting'),
'J': ('白石问天','内阙台阶','层叠踏步','通天玉阶','读书',
    'Under a lintel above layered steps, one ribbon of ivory stairs climbs into luminous haze. One faint constellation is inlaid into a single riser.',
    'one seated reader holding an open scroll with an unreadable surface', 'a fingertip steadies an existing scroll edge', 'the edge flexes in the breeze','ease backwards slightly along the landing'),
'W': ('镜池藏星','水榭','倒影纵深','玉池星轨','抚琴',
    'From the shade of a waterside pavilion, a jade pool fills the lower third; a thin star trail exists only in the reflection, not in the pale sky.',
    'a seated musician with a single guqin on a low stand above the water', 'one fingertip brushes an existing string', 'small ripples fade without doubling any figure', 'hold a fixed low view along the pool'),
'C': ('柱影无尽','柱廊','单点透视','无尽回廊','练字',
    'Successively finer dark columns vanish into a single luminous corridor. A perfect arc of ivory light hangs at its vanishing point.',
    'one calligrapher seated at a desk with inkstone, brush and blank paper', 'a brush tip travels a few millimeters without forming text', 'mist curls past the nearest column','move forward almost imperceptibly on axis'),
'G': ('花庭开云','花厅','古枝横切','云上海棠','出游',
    'A horizontal dark bough frames one vast floating garden of silver flowering trees. One translucent petal remains suspended above its canopy.',
    'two walkers mid-step side by side on a paved path through the shaded hall', 'the pair completes a single slow step together', 'two loose petals drift past the sill','track to the right at walking pace over one short step'),
'X': ('浮岛相望','桥亭','低地平线','悬岛宫阙','抚琴',
    'Seen through a shadowed bridge pavilion over a low horizon, one distant suspended palace island floats on a fine arc of muted gold.',
    'a seated musician with a single guqin on a low table inside the pavilion', 'a fingertip touches one existing string', 'a thin cloud passes below the island','pull back very slowly into the shade'),
'D': ('檐下白练','宫墙内','横向巨幕','万丈云瀑','听雨',
    'A long opening under a smooth palace wall frames a single far curtain of white cloud falling behind sparse eave drips. One silver point hangs still inside the veil.',
    'one seated listener by a rain chain beneath the eave', 'the listener stays still as one droplet falls', 'vapor falls vertically with a soft trailing edge','hold a level static view')}
LOOK = {
 'dawn': ('金雾初晓','pale champagne dawn backlight from upper left, cloud white and warm ivory haze'),
 'night': ('月白银蓝','cool silver-blue moonlit haze from upper left, luminous pearl white mist'),
 'dusk': ('松墨暮金','low antique-gold dusk light from upper left, ink-green shadows and silver vapor')}


CUTS={'P':'顺柱影向上，停在松枝最远端','M':'让圆洞遮去杂景，视线落到月缘细环','F':'沿斜檐向下读到雾瀑底端','D':'以平檐为界，让白瀑铺开','J':'沿阶边向亮处攀升，停在云线','H':'压低栏线，露出云上孤峰','W':'循水面亮点下移，在倒影里发现星轨','C':'把视线交给柱列尽头的弧光','G':'顺横枝移向花庭，留一瓣静止','X':'在低天际线上方留白，让悬岛显形'}


def make(key, look, ratio, seconds, brief, empty):
    name, zone, frame, vista, act, view, props, action, env, move = VIEWS[key]
    if empty:
        act, props, action = '无人', 'empty spaces without humans or furniture', 'no people enter'
    else:
        props += ', tiny figures 2-6% of frame height in pale blue ancient Chinese robes, hems lifted gently to the right'
        action += '; sleeve edges and hems breathe softly to the right'
    layout = ('Vertical: stack dark eave above, vista in the middle and a scale marker below; preserve the central safe area.'
              if ratio == '9:16' else 'Horizontal: leave negative space beyond the near side frame; retain a stable horizon.')
    still = (f'{view} In the shaded middle ground: {props}. {brief} {LOOK[look][1]}. {layout} '
             'Mythically oversized minimalist Chinese celestial sanctuary. View from within, 28mm, level straight verticals. '
             'Charcoal timber, pale jade rail with a narrow bronze seam, subdued dark stone reflection, quiet photoreal cinematic CG. '
             'Dark threshold, calm middle, one luminous wonder; one ancient astronomical hint only. Light breeze left to right. '
             f'Single {ratio} image. No duplicated reflections, ornate roof city, modern machines, aerial view, battle, text, UI, collage or watermark.')
    motion = (f'One {seconds}-second take. Preserve the actual opening view: fixed pillars, rooflines, horizon, reflections, scale, lighting and existing props. '
              f'Until second {seconds-1}, {move}; {action}; {env}. Keep wind left to right. Ease to a stop; hold the last second steady. '
              'No new objects, text, duplicate figures, geometry drift, cuts, sudden zoom, dialogue or score.')
    return dict(title=name,space=zone,frame=frame,wonder=vista,activity=act,move=move,still=still,motion=motion)
