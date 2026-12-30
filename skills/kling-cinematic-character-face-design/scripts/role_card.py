"""Local character handoff. Never follows paths from a card or contacts a service."""
from pathlib import Path
import argparse, hashlib, json, sys

FIELDS = ('项目','角色ID','姓名','版本','定稿日期','候选编号','来源','原任务索引','提示词版本','身份保持项','造型保持项','允许调整','定稿状态','用户确认范围','人工验收','验收证据','未决冲突','上传范围','素材用途')
VIEWS = ('正脸近景','全身正面','全身侧面','全身背面')
INVALID = ('未填','待填','未知','未确认','待确认','待审','未核验','未核实','不适用','无','-')

def load(path):
    return json.loads(Path(path).read_text(encoding='utf-8-sig'))

def verify(condition, message):
    if not condition:
        raise ValueError(message)

def required(x, field):
    verify(isinstance(x,str) and x.strip() and x.strip() not in INVALID, field+' 缺失或未确认')

def fingerprint(image):
    p = Path(image)
    verify(p.is_file() and 0 < p.stat().st_size <= 30*1024**2, '需明确提供不超过 30 MB 的本地图片')
    data = p.read_bytes()
    ext = p.suffix.lower()
    verify((ext=='.png' and data.startswith(b'\x89PNG\r\n\x1a\n')) or (ext in ('.jpg','.jpeg') and data.startswith(b'\xff\xd8\xff')), '仅接收文件头匹配的 PNG/JPEG')
    return {'文件名':p.name,'SHA256':hashlib.sha256(data).hexdigest()}

def validate(card):
    verify(isinstance(card,dict) and set(card)==set(FIELDS),'请使用当前交接模板，不要写入额外凭据或付款字段')
    for k in FIELDS:
        if k=='验收证据':continue
        if k in ('允许调整','上传范围','候选编号','原任务索引','提示词版本','未决冲突'):
            verify(isinstance(card[k],str) and card[k].strip(), k+' 未填写')
        else:required(card[k],k)
    verify(card['定稿状态']=='已选' and card['人工验收']=='通过' and card['未决冲突']=='无','仅接收已选、通过人工验收且无未决冲突的版本')
    verify(card['来源'] in ('选角定稿','设计定稿','用户已有'),'来源未识别')
    if card['来源']=='选角定稿':required(card['候选编号'],'候选编号')
    if card['来源']!='用户已有':
        required(card['原任务索引'],'原任务索引');required(card['提示词版本'],'提示词版本')
    kind=card['素材用途']
    verify(kind in ('四视图','身份参考','剧情首帧'),'素材用途未识别')
    cols=VIEWS if kind=='四视图' else ('单幅观察',)
    evidence=card['验收证据']
    verify(isinstance(evidence,dict) and set(evidence)==set(cols),'验收位置不完整或与素材用途不符')
    for x in cols:required(evidence[x],x)

def seal(card,image):
    validate(card)
    return {'格式':'role-card/1','角色':card,'采用媒体':fingerprint(image)}

def receive(bundle,image,usage):
    verify(isinstance(bundle,dict) and set(bundle)=={'格式','角色','采用媒体'} and bundle['格式']=='role-card/1','交接格式不匹配')
    card=bundle['角色'];validate(card)
    verify(bundle['采用媒体']==fingerprint(image),'文件名或内容不同，重新核实定稿')
    verify(usage in ('identity','first'),'接收用途无效')
    if usage=='first':verify(card['素材用途']=='剧情首帧','身份参考或四视图不可直接作剧情首帧')
    return {'角色ID':card['角色ID'],'版本':card['版本'],'素材用途':card['素材用途'],'本地结果':'字段和文件一致，仍须人工核对内容和授权','可直接提交':False}

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    subs=parser.add_subparsers(dest='mode',required=True)
    for mode in ('seal','check'):
        s=subs.add_parser(mode);s.add_argument('card');s.add_argument('image')
        if mode=='seal':s.add_argument('--out',required=True)
        else:s.add_argument('--use',required=True,choices=['identity','first'])
    a=parser.parse_args();card=load(a.card)
    if a.mode=='seal':
        data=seal(card,a.image)
        with Path(a.out).open('x',encoding='utf-8') as f:json.dump(data,f,ensure_ascii=False,indent=2)
        print('已建立本地交接卡，不含任务授权')
    else:print(json.dumps(receive(card,a.image,a.use),ensure_ascii=False))

if __name__=='__main__':
    try:main()
    except (OSError,ValueError,TypeError) as exc:sys.exit(str(exc))
