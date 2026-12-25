"""逐页、逐行无损切分；复杂布局保留整页，等待布局恢复。"""
import hashlib
import re

VERSION='page-line-candidate-v1'
CONFIG={'soft_max_chars':1200,'overlap_chars':0,'page_boundary':'never_cross',
        'table_policy':'preserve_entire_page_candidate','offset_unit':'Unicode character, end-exclusive'}


def digest(text):
    return hashlib.sha256(text.encode()).hexdigest()


def split_page(text, max_chars=1200):
    if max_chars < 32:
        raise ValueError('max_chars too small')
    if not text:
        return []
    lines=[line.strip() for line in text.splitlines() if line.strip()]
    numeric=sum(bool(re.search(r'\d',line)) for line in lines)/max(1,len(lines))
    fragmented=len(lines)>=20 and sum(len(line)<=3 for line in lines)/len(lines)>.45
    table=bool(re.search(r'specifications|doorcontroller|imagesensor|detection method',text,re.I)) or (len(lines)>=15 and numeric>.25)
    if table or fragmented:
        return [{'start':0,'end':len(text),'text':text,'kind':'layout_page',
                 'flags':['layout_review_required']+(['oversize_page'] if len(text)>max_chars else [])}]
    # 行是最小不可拆单元，保留空行、表头候选和单位；超长单行仅打标，不截断。
    spans=[];start=0;end=0
    for line in text.splitlines(keepends=True):
        if end>start and end-start+len(line)>max_chars:
            spans.append((start,end));start=end
        end+=len(line)
    if end>start:spans.append((start,end))
    return [{'start':a,'end':b,'text':text[a:b],'kind':'line_group',
             'flags':['oversize_line'] if b-a>max_chars else []} for a,b in spans]
