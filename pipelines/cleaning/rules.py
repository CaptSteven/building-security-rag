"""只规范格式，不猜测型号、参数、单位、词间空格或表格结构。"""
import hashlib
import re
from collections import Counter

VERSION='layout-checked-whitespace-v2'
RULES={
    'normalize_line_ending':'CRLF/CR 等换行统一为 LF，保留页边界',
    'remove_bom':'移除文本中的 Unicode BOM，记录变化',
    'remove_control':'移除除制表/换行以外的 C0/DEL 控制字符',
    'normalize_space':'NBSP 与窄不换行空格转为普通空格',
    'collapse_horizontal_space':'行内连续普通空格/制表符合并为单空格',
    'trim_line_edges':'清理每行首尾的普通空格',
    'collapse_blank_lines':'连续空行最多保留两行；移除的行保留映射记录',
    'join_split_degree':'仅当同页版面文本中度数连续且邻近文字一致时，去除数字间的断行，保留核验标记',
}

# Whole lines only. Never infer a value from adjacent table cells alone.
SPLIT_DEGREE = re.compile(r'(?m)^(?:[0-9]{1,2}\n){1,2}[0-9]{1,2}°')


def confirmed_breaks(text, layout):
    breaks = set()
    for match in SPLIT_DEGREE.finditer(text):
        value = match.group().replace('\n', '')
        if len(value) > 4:
            continue
        left = ''.join(text[:match.start()].split())[-5:]
        right = ''.join(text[match.end():].split())[:5]
        # The number itself must be contiguous BEFORE dropping layout whitespace.
        for hit in re.finditer(r'(?<![0-9.])' + re.escape(value), layout):
            before = layout[layout.rfind('\n', 0, hit.start())+1:hit.start()]
            after = layout[hit.end():].partition('\n')[0]
            if ((len(left) == 5 and ''.join(before.split()).endswith(left)) or
                    (len(right) == 5 and ''.join(after.split()).startswith(right))):
                breaks.update(match.start()+i for i, c in enumerate(match.group()) if c == '\n')
                break
    return breaks


def text_hash(text):
    return hashlib.sha256(text.encode('utf-8')).hexdigest()


def clean_page(raw, read_layout=None):
    output=[];mapping=[];counts=Counter();raw_pos=0;clean_pos=0;blank_count=0
    for number,piece in enumerate(raw.splitlines(keepends=True),1):
        body=piece.rstrip('\r\n\v\f\x85\u2028\u2029')
        ending=piece[len(body):]
        operations=[]
        if ending and ending!='\n':operations.append('normalize_line_ending')
        for name,pattern,replacement in [
            ('remove_bom','\ufeff',''),
            ('remove_control',r'[\x00-\x08\x0e-\x1f\x7f]',''),
            ('normalize_space',r'[\u00a0\u202f]',' '),
            ('collapse_horizontal_space',r'[ \t]+',' '),
        ]:
            changed=re.sub(pattern,replacement,body)
            if changed!=body:operations.append(name)
            body=changed
        trimmed=body.strip(' ')
        if trimmed!=body:operations.append('trim_line_edges')
        body=trimmed
        blank_count=blank_count+1 if not body else 0
        if blank_count>2:
            cleaned='';operations.append('collapse_blank_lines')
        else:
            cleaned=body+('\n' if ending else '')
        output.append(cleaned)
        mapping.append(dict(raw_line=number,raw_start=raw_pos,raw_end=raw_pos+len(piece),
                            clean_start=clean_pos,clean_end=clean_pos+len(cleaned),operations=operations))
        counts.update(operations);raw_pos+=len(piece);clean_pos+=len(cleaned)
    text=''.join(output)
    if read_layout and SPLIT_DEGREE.search(text):
        breaks = confirmed_breaks(text, read_layout())
        removed = 0
        for i, line in enumerate(mapping):
            line['clean_start'] -= removed
            if output[i].endswith('\n') and line['clean_end']-1 in breaks:
                output[i] = output[i][:-1]
                line['operations'].append('join_split_degree')
                counts['join_split_degree'] += 1
                removed += 1
            line['clean_end'] -= removed
        text = ''.join(output)
    # 数字、非空白标点与字母等内容必须完整保留；控制字符/BOM 是唯一允许删除的非空白字符。
    def protected(value):return re.sub(r'\s|\ufeff|[\x00-\x08\x0e-\x1f\x7f]','',value)
    if protected(raw)!=protected(text):raise ValueError('清洗改变了受保护内容')
    return text,mapping,dict(counts)


def quality_flags(raw,cleaned,changes=None):
    flags=[]
    if changes and changes.get('join_split_degree'):
        flags.append('degree_layout_checked')
    if SPLIT_DEGREE.search(cleaned):
        flags.append('split_degree_review')
    chars=len(re.sub(r'\s','',cleaned))
    if not chars:flags.append('empty_or_image_page')
    elif chars<30:flags.append('sparse_text_page')
    if '\ufffd' in raw:flags.append('replacement_character')
    if re.search(r'[A-Za-z]{45,}',raw):flags.append('possible_fused_words')
    lines=[line.strip() for line in cleaned.splitlines() if line.strip()]
    if len(lines)>=20 and sum(len(s)<=3 for s in lines)/len(lines)>.6:
        flags.append('fragmented_short_lines')
    if len(lines)>=8 and sum(bool(re.search(r'\d',s)) for s in lines)/len(lines)>.65:
        flags.append('numeric_layout_review')
    return flags
