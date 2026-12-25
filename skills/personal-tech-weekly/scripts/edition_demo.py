"""Synthetic fixed examples. Uses no workspace state or public collectors."""
import re
from sample import packets,example,DATE
from edition_rank import COLUMNS
from ranking import merge,day
from edition_rank import classify
from edition_store import monday
import weekly as W

def fixture(practice,seen):
    names=(['edge/compact','bench/meter'] if practice else
           ['viz/axis','wave/studio','plot/palette','bridge/tools','ship/roll','paper/reader'])
    kind='practice' if practice else 'base'
    public,_,sources=merge(packets(),day(DATE))
    notes=example()['edit']['entries']
    lead=('模拟需求：同一台机器跑短输入正常，换长文就出现显存不足。先定位峰值，再考虑转换模型。'
          if practice else '怎样让论文插图保持一致、找回一段采访，或给助手提供受限的查询？这次用四个正文名额和两个遗珠位置演示。')
    p=dict(date=DATE,issue=monday(DATE),edition=kind,personal=False,session=True,
           limit=4,sources=sources,warnings=[],items=[],avoid=[x['family'] for x in seen],
           edit=dict(lead=lead,reviews={},entries={},tasks=[]))
    for i,name in enumerate(names):
        r=public[name];_,domains,cluster=classify(r)
        r.update(fresh=False,domains=sorted(domains),cluster=cluster,heat=[4.95,4.8,4.65,4.5,3.5,3.3][i],exception=None)
        p['items'].append(r)
        p['edit']['reviews'][name]=dict(verified=True,docs='ok',usability='ok',maintenance='ok',
                domain=sorted(domains)[0],family=cluster or name.replace('/','-'),
                rates={k:4 for k in COLUMNS[kind] if k!='heat'})
        note=notes[name]
        if name=='viz/axis':
            note['features']+='例如同一页上方放一张跨栏的趋势图，下方并排放两张分组图。三张图的画布宽度可以不同，读者看到的刻度文字却能保持同样大小。'
            note['scene']='论文返修时，审稿人要求把一张大图拆成三张，图例也要随数据一起更新。'
            note['why']='把版面尺寸保存在绘图参数里，重跑实验就能按同一规格出图，省去每次在文档里逐张调字号的工作。'
        if name=='wave/studio':
            note['features']+='同一个话题可能在开场和结尾分别出现。把这两处标上同一个主题，整理稿件时就能来回试听，也能把引用位置交给负责核稿的人。'
            note['scene']='记者整理人物访谈时，受访者可能在后半段补充了一个重要条件，单看前面的回答容易误引。'
            note['why']='带原始时间的片段能让编辑快速回到两处原话，判断引文是否需要补上这个条件。'
        if name=='bridge/tools':
            note['features']+='例如查询某个版本还有多少问题待修复，助手只提交版本号，得到一条计数结果。维护者可以让问题详情和提交人信息留在原系统。'
            note['scene']='版本上线前，项目负责人要知道是否还有阻塞问题，但参会人员不需要阅读工单内容。'
            note['why']='只提供按版本统计的结果，就能回答是否需要延后发布，同时缩小共享范围。'
        if name=='ship/roll':
            note['use']='一次小更新可能把编译工具、临时缓存和应用文件一起打进容器镜像。这个工具比较前后两版镜像，列出新增、删除及体积变化最大的文件。'
            note['features']+='这样可以把正常增长的业务文件和意外带入的依赖分开查看。'
            note['features']+='例如新增的几百兆来自一套编译工具，可以继续对照构建记录，判断它只在编译时用到，还是运行时也离不开。'
            note['difference']+='一个常见误区是在下一层删除上一层的临时文件。容器里虽然看不见它们，早先生成的层却仍要随镜像分发。'
            note['caveat']+='重新构建后最好在干净环境启动一次，确认没有误删运行依赖。'
            note['brief']='按构建层列出两个容器镜像之间新增的文件。若一次很小的代码改动让镜像体积翻倍，可以先检查构建缓存和新依赖，再决定是否要改代码。'
        if name=='plot/palette':
            note['brief']='给彩色统计图做打印前检查。报告需要同时发电子版和黑白纸质版时，红色和绿色的两条曲线在纸上可能几乎一样。先预览灰度下哪些曲线会混在一起，再比较虚线、点线和不同标记的效果，最后按实际尺寸试印。'
        if name=='paper/reader':
            note['brief']='读取扫描论文时保留每段文字的页内位置。整理多篇论文的实验数据时，如果某一项结果比其他研究大十倍，可以从导出记录回到对应区域，逐个核实负号、小数点和单位。双栏论文仍要抽查阅读顺序。'
        if name=='edge/compact':
            note['why']='若短问题正常、长对话才失败，先查 P02 的曲线。压缩只能释放部分常驻空间，不能直接消除随输入长度增加的缓存。如果瓶颈在缓存上，调低精度的收益可能不够抵消答案质量的下降。'
            note['scene']+='保留原始权重及推理参数，转换输出另存为新文件，以便做成对比较。'
            note.update(cost='需要支持目标格式的推理框架，以及保留两份权重的空间。',priority='先观察')
            note['try']='同一道数字题分别测试两种精度，核对结果与峰值。'
        if name=='bench/meter':
            note['features']+='每条曲线从模型载入前开始记录，分别标注首个输入到达、首字输出以及生成结束。先注意哪些峰值在预热后消失，再观察哪些会随着上下文长度稳定增长。'
            note['difference']+='例如两次实验的峰值都低于 8 GB，并不能说明它们适合相同的批量。加载时出现一次短峰值，与每多生成一段文字就增加的缓存，对后续并发的影响不同。'
            note['scene']+='固定生成长度，给短输入添加同样结构的段落，逐步拉长输入，不要在同一轮又更换模型。'
            note['why']+='比较时同时记录首字等待和最终输出长度。若缩短上下文明显降低峰值且答案仍保留关键事实，就有理由先改切分策略，不必立刻重新下载模型。'
            note.update(cost='需要能导出显存采样记录的本地环境，短输入先跑一次预热。',priority='可试用')
            note['try']='固定批量为一，每次将输入长度翻倍，比较三次峰值。'
        p['edit']['entries'][name]=note
    p['source_id']=W.seal(p)
    return p

def demo(render):
    seen=[];result=[]
    for practice in (False,True):
        md,rows=render(fixture(practice,seen))
        assert not set(x['repo'] for x in seen).intersection(r['repo'] for r in rows)
        seen.extend(rows)
        md=re.sub(r'\[([\w/-]+)\]\(https://github\.com/[^)]+\)',r'\1',md)
        result.append(md.replace('采集日期：','> 离线样例，项目和数字均为虚构，不提供真实仓库链接。\n\n模拟日期：'))
    return '\n---\n\n'.join(result)
