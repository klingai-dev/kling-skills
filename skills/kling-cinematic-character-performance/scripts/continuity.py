# 2026-12-29: model-specific duration check.
"""Check the written cut list only; never generates, uploads or scores video."""
import json,sys
from role_card import load,required,verify

def inspect(rows,model="4.5"):
    verify(model in ("4.5","4.0"),"未知模型")
    maximum=45 if model=="4.5" else 30
    verify(isinstance(rows,list) and rows,'需要非空的镜头列表')
    seen=set();notes=[];prev=None;seconds=0
    for row in rows:
        verify(isinstance(row,dict),'每个镜头应为一条记录')
        for k in ('镜号','目标','触发','反应'):required(row.get(k),k)
        name=row['镜号'].strip();verify(name not in seen,'镜号重复：'+name);seen.add(name)
        sec=row.get('秒');verify(type(sec)==int and 3<=sec<=maximum,name+f' 单次视频时长需为 3–{maximum} 整秒');seconds+=sec
        for field in ('入镜','出镜'):
            entry=row.get(field)
            verify(isinstance(entry,dict) and entry,name+' 缺少'+field+'记录')
            for k,x in entry.items():required(k,'连续性项目');required(x,name+' '+k)
        exceptions=row.get('有意变化',{})
        verify(isinstance(exceptions,dict),name+' 变化说明应为逐项记录')
        diffs=set()
        if prev:
            before=prev['出镜'];after=row['入镜']
            for k in sorted(set(before)|set(after)):
                if before.get(k)==after.get(k):continue
                diffs.add(k)
                item={'切点':prev['镜号']+'→'+name,'项目':k,'上一镜':before.get(k),'本镜':after.get(k)}
                if k not in before or k not in after:item['状态']='缺项'
                elif k in exceptions:
                    required(exceptions[k],name+' 变化依据')
                    item.update({'状态':'有意变化，待人工确认','理由':exceptions[k]})
                else:item['状态']='待修正'
                notes.append(item)
        verify(set(exceptions)<=diffs,name+' 存在无对应切点差异的说明')
        prev=row
    return {'镜数':len(rows),'计划秒数':seconds,'差异':notes,'仅文本检查':True,'生成任务':0}

if __name__=='__main__':
    try:
        verify(len(sys.argv) in (2,3),'请传入镜头表 JSON')
        result=inspect(load(sys.argv[1]),sys.argv[2] if len(sys.argv)==3 else "4.5");print(json.dumps(result,ensure_ascii=False,indent=2))
        if result['差异']:sys.exit(2)
    except (ValueError,TypeError,OSError) as exc:sys.exit(str(exc))
