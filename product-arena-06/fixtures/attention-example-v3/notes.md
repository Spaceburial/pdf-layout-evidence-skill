# Attention Is All You Need

> Case：public-attention-example｜状态：success｜说明：已阅读15页抽取文本与必要页块，覆盖完整章节层级；所有正文论断均配置真实页块回链。原文内部数值差异、附录图注阅读范围与未联网验证范围已登记，不构成笔记内容缺失。

> 任务摘要：公开论文示例（不是组织方正式案例）：完整覆盖26个章节节点、19个知识点和45条逐字页块来源；验证notes_markdown内联正文同步，并如实记录原文英法BLEU差异。

## 论文卡片

### 元数据

| 字段 | 内容 |
|---|---|
| title | Attention Is All You Need |
| authors | ["Ashish Vaswani", "Noam Shazeer", "Niki Parmar", "Jakob Uszkoreit", "Llion Jones", "Aidan N. Gomez", "Łukasz Kaiser", "Illia Polosukhin"] |
| year | 2017 |
| venue | 31st Conference on Neural Information Processing Systems (NIPS 2017), Long Beach, CA, USA. |
| arxiv | arXiv:1706.03762v7 [cs.CL] 2 Aug 2023 |
| study_type | 神经网络架构方法与机器翻译/英语成分句法分析实验研究 |
| example_scope | 公开论文示例，不是组织方正式案例 |

### 科学字段

| 字段 | 内容 |
|---|---|
| 研究问题 | Q1．研究问题是：能否摒弃递归，完全依靠注意力机制建模输入与输出之间的全局依赖，同时提高序列转导的并行性与翻译质量。〔原文〕 证据：S1#p0002-b004 |
| 研究缺口 | G1．递归模型按符号位置顺序计算，其固有顺序性阻碍训练样本内部并行；长序列下显存限制批量时，这一问题更突出。〔原文〕 证据：S1#p0002-b003<br>G2．既有注意力机制虽然能建模不受距离限制的依赖，但除少数工作外通常仍与递归网络结合使用。〔原文〕 证据：S1#p0002-b004<br>G3．作者将研究缺口限定为其所知范围内：此前缺少完全依赖自注意力、且不用序列对齐RNN或卷积来计算输入输出表示的转导模型。〔原文〕 证据：S1#p0002-b008 |
| 数据与材料 | D1．翻译训练使用WMT 2014英德约4.5 million句对和约37000 tokens的共享源目标BPE词表；英法使用36M句和32000 word-piece词表；每批约含25000源tokens与25000目标tokens。〔原文〕 证据：S1#p0007-b007<br>D2．句法分析使用WSJ/Penn Treebank约40K训练句，半监督设置另用约17M句的高置信度与BerkleyParser语料；两种设置词表分别为16K和32K tokens。〔原文〕 证据：S1#p0009-b038<br>D3．翻译数据用途必须区分：模型变体在英德newstest2013开发集评估，表2主结果在英德/英法newstest2014测试集报告。〔原文〕 证据：S1#p0009-b001；S1#p0008-b001<br>D4．句法分析在Section 22开发集选择少量dropout、学习率和beam size设置，表4结果报告于WSJ Section 23。〔原文〕 证据：S1#p0009-b038；S1#p0010-b001 |
| 方法与条件 | M1．编码器与解码器均由N=6个相同层堆叠。各子层使用残差连接后接层归一化；解码器增加对编码器输出的多头注意力，并以掩码和输出偏移保持自回归。〔原文〕 证据：S1#p0003-b003；S1#p0003-b004<br>M2．缩放点积注意力将查询与所有键的点积除以√dk，再经softmax得到值的权重；多个查询、键和值分别打包为Q、K、V矩阵计算。〔原文〕 证据：S1#p0004-b005<br>M3．多头注意力对Q/K/V进行不同的学习线性投影并并行计算注意力，拼接后再次投影；基本配置采用h=8、dk=dv=dmodel/h=64。〔原文〕 证据：S1#p0004-b010；S1#p0005-b001；S1#p0005-b002<br>M4．注意力有三种用途：编码器—解码器注意力的Q来自前一解码器层而K/V来自编码器输出；编码器自注意力的Q/K/V同源；解码器自注意力把非法连接对应的softmax输入置为−∞。〔原文〕 证据：S1#p0005-b004<br>M5．基础模型的逐位置前馈网络由两次线性变换和中间ReLU组成，跨位置使用相同变换、不同层使用不同参数，dmodel=512且dff=2048。〔原文〕 证据：S1#p0005-b006；S1#p0005-b008<br>M6．两个嵌入层与pre-softmax线性变换共享同一权重矩阵，嵌入层还将权重乘以√dmodel。〔原文〕 证据：S1#p0005-b010<br>M7．模型在编码器和解码器底部把与嵌入同维的位置编码加到输入嵌入上；正弦/余弦方案用于注入顺序信息，作者也实验了学习式位置嵌入。〔原文〕 证据：S1#p0006-b009；S1#p0006-b010<br>M8．优化器为Adam，β1=0.9、β2=0.98、ϵ=10−9；学习率先预热再按步数平方根的倒数衰减，warmup_steps=4000。〔原文〕 证据：S1#p0007-b011；S1#p0007-b013<br>M9．正则化包括各子层输出及嵌入与位置编码之和上的dropout，以及标签平滑；基础模型Pdrop=0.1、ϵls=0.1。〔原文〕 证据：S1#p0008-b007 |
| 主要发现 | F1．在WMT 2014英德newstest2014测试上，大模型达到28.4 BLEU，较此前最佳结果（含集成）高逾2.0 BLEU；训练耗时3.5天，使用8块P100 GPU。〔原文〕 证据：S1#p0008-b012；S1#p0008-b001；S1#p0001-b011<br>F2．英文—法文大模型结果在同一PDF内不一致：摘要与表2为41.8 BLEU，机器翻译正文为41.0 BLEU；本笔记保留差异，不擅自统一。〔原文〕 证据：S1#p0001-b011；S1#p0008-b001；S1#p0008-b003；S1#p0008-b012<br>F3．在WSJ Section 23上，4层Transformer的WSJ-only结果为91.3 F1、半监督结果为92.7 F1；作者报告其优于除Recurrent Neural Network Grammar外的此前模型，后者在表4为93.3 F1。〔原文〕 证据：S1#p0010-b001；S1#p0010-b002<br>F4．消融结果显示，减小注意力键维度会损害质量，更大模型与dropout有助于性能，学习式与正弦位置编码的结果接近。〔原文〕 证据：S1#p0009-b036 |
| 结论 | C1．作者将Transformer结论为完全基于注意力的序列转导模型，以多头自注意力取代编码器—解码器架构中常用的递归层。〔原文〕 证据：S1#p0010-b005<br>C2．作者计划把Transformer扩展到文本以外的输入输出模态，研究局部/受限注意力以高效处理图像、音频和视频等大输入输出，并研究减少生成的顺序性。〔原文〕 证据：S1#p0010-b005 |
| 作者明确限制 | L1．作者明确指出，Transformer把任意位置关联所需操作降为常数的代价是注意力加权位置平均造成有效分辨率下降，并以多头注意力抵消该影响。〔原文〕 证据：S1#p0002-b007<br>L2．对很长序列，作者提出仅关注以输出位置为中心、大小为r的邻域，但这会把最大路径长度增至O(n/r)，并将该方案留作未来工作。〔原文〕 证据：S1#p0007-b001 |
| 笔记推断限制 | I1．笔记推断：论文以英语成分句法分析检验跨任务泛化，且作者说明只进行少量超参实验；这些结果不能单独证明对所有语言、模态或任务都普遍泛化。〔推断〕 证据：S1#p0009-b038；S1#p0010-b002 |
| 复现资源与条件 | R1．复现需按原文准备WMT 2014英德/英法训练数据及相应子词词表，并按近似序列长度组织批次；开发集与测试集不可混用。〔原文〕 证据：S1#p0007-b007；S1#p0009-b001；S1#p0008-b001<br>R2．训练硬件为一台机器的8块NVIDIA P100 GPU；基础模型每步约0.4秒、训练100,000步或12小时，大模型每步1.0秒、训练300,000步（3.5天）。〔原文〕 证据：S1#p0007-b009<br>R3．复现训练还需采用论文给出的Adam超参、学习率预热/反平方根衰减、dropout与标签平滑设置，不能只复现网络层结构。〔原文〕 证据：S1#p0007-b011；S1#p0007-b013；S1#p0008-b007<br>R4．翻译推理中，基础模型平均最后5个、间隔10分钟的检查点，大模型平均最后20个检查点；beam size=4、长度惩罚α=0.6，最大输出长度为输入长度+50。〔原文〕 证据：S1#p0008-b012；S1#p0008-b013<br>R5．原文给出的训练与评估代码地址为https://github.com/tensorflow/tensor2tensor；本示例只记录该地址，未联网核验当前可访问性或版本。〔原文〕 证据：S1#p0010-b005 |

## 原文章节与论证

### 1. Abstract

- 章节 ID：S_ABSTRACT；父级：—；页码：1
- 覆盖状态：summarized
- 本节目的：概括架构创新、两项翻译主结果和跨任务泛化。
- 章节摘要：摘要提出完全基于注意力的Transformer，并报告WMT 2014英德28.4 BLEU、超过既有最佳结果（含集成）逾2 BLEU，以及英法单模型41.8 BLEU、八块GPU训练3.5天；还报告在英语成分句法分析上的泛化。 证据：S1#p0001-b011
- 承接关系：以摘要中的动机与结果引出正文的递归计算问题。

### 2. 1 Introduction

- 章节 ID：S1；父级：—；页码：2
- 覆盖状态：summarized
- 本节目的：从递归计算瓶颈和既有注意力的使用方式引出研究问题。
- 章节摘要：引言指出递归计算的固有顺序性阻碍训练样本内部并行，既有注意力多与递归网络结合；由此提出完全依赖注意力、可更充分并行的Transformer。 证据：S1#p0002-b003；S1#p0002-b004
- 承接关系：下一节进一步区分卷积序列模型、自注意力与本文定位。

### 3. 2 Background

- 章节 ID：S2；父级：—；页码：2
- 覆盖状态：summarized
- 本节目的：说明减少顺序计算的既有路线、自注意力定义和论文创新边界。
- 章节摘要：背景回顾卷积序列模型与自注意力，指出卷积关联远距离位置的操作数随距离增长，而Transformer将其降为常数，并以多头注意力缓解加权平均造成的有效分辨率下降；作者据此提出完全依赖自注意力的转导模型。 证据：S1#p0002-b007；S1#p0002-b008
- 承接关系：由背景中的架构权衡进入模型各组成部分。

### 4. 3 Model Architecture

- 章节 ID：S3；父级：—；页码：2–3
- 覆盖状态：summarized
- 本节目的：给出总体数据流和自回归生成方式。
- 章节摘要：模型采用编码器—解码器结构；编码器将符号表示映射为连续表示，解码器以自回归方式逐元素生成输出，整体由堆叠自注意力和逐位置全连接层构成。 证据：S1#p0002-b011；S1#p0003-b001
- 承接关系：后续子节依次说明层堆叠、注意力、前馈网络、嵌入和位置编码。

### 5. 3.1 Encoder and Decoder Stacks

- 章节 ID：S3_1；父级：S3；页码：3
- 覆盖状态：summarized
- 本节目的：定义编码器/解码器层数、子层连接和自回归约束。
- 章节摘要：基础模型的编码器和解码器均由N=6层组成；每层使用残差连接与层归一化；解码器额外含编码器输出注意力，并用掩码和输出偏移保证位置i仅依赖其前已知输出。 证据：S1#p0003-b003；S1#p0003-b004

### 6. 3.2 Attention

- 章节 ID：S3_2；父级：S3；页码：3–5
- 覆盖状态：summarized
- 本节目的：建立Q/K/V注意力的共同定义，为三种具体用法作准备。
- 章节摘要：注意力把查询和键值对映射为输出；输出是值的加权和，权重由查询与对应键的兼容性函数计算。 证据：S1#p0003-b006；S1#p0004-b003

### 7. 3.2.1 Scaled Dot-Product Attention

- 章节 ID：S3_2_1；父级：S3_2；页码：4
- 覆盖状态：summarized
- 本节目的：给出核心注意力公式及缩放动机。
- 章节摘要：缩放点积注意力先计算查询与所有键的点积，除以√dk后softmax得到值权重；作者认为大dk下未缩放点积会使softmax进入梯度极小的区域，因此进行缩放。 证据：S1#p0004-b005；S1#p0004-b007

### 8. 3.2.2 Multi-Head Attention

- 章节 ID：S3_2_2；父级：S3_2；页码：4–5
- 覆盖状态：summarized
- 本节目的：说明多头投影、拼接和维度配置。
- 章节摘要：多头注意力将Q/K/V用不同学习投影映射后并行执行注意力，拼接再投影；基本配置采用h=8、dk=dv=dmodel/h=64，以联合关注不同位置的不同表示子空间。 证据：S1#p0004-b010；S1#p0005-b001；S1#p0005-b002

### 9. 3.2.3 Applications of Attention in our Model

- 章节 ID：S3_2_3；父级：S3_2；页码：5
- 覆盖状态：summarized
- 本节目的：区分注意力在编码器、解码器及二者之间的三种用途。
- 章节摘要：编码器—解码器注意力的Q来自前一解码器层、K/V来自编码器输出；编码器自注意力的Q/K/V同源；解码器自注意力通过将非法连接置为−∞来保持自回归。 证据：S1#p0005-b004

### 10. 3.3 Position-wise Feed-Forward Networks

- 章节 ID：S3_3；父级：S3；页码：5
- 覆盖状态：summarized
- 本节目的：定义注意力之外的逐位置非线性变换。
- 章节摘要：基础模型对每个位置独立且相同地应用两次线性变换和中间ReLU；跨位置共享变换、不同层使用不同参数，dmodel=512、dff=2048。 证据：S1#p0005-b006；S1#p0005-b008

### 11. 3.4 Embeddings and Softmax

- 章节 ID：S3_4；父级：S3；页码：5
- 覆盖状态：summarized
- 本节目的：说明token表示、下一token概率和权重共享。
- 章节摘要：输入和输出token使用学习嵌入，两个嵌入层与pre-softmax线性变换共享权重，嵌入权重乘以√dmodel。 证据：S1#p0005-b010

### 12. 3.5 Positional Encoding

- 章节 ID：S3_5；父级：S3；页码：6
- 覆盖状态：summarized
- 本节目的：在无递归、无卷积模型中注入序列顺序信息。
- 章节摘要：在编码器和解码器底部将正弦/余弦位置编码加到输入嵌入；学习式位置嵌入与之结果接近，作者选择正弦版本以期外推到更长序列。 证据：S1#p0006-b009；S1#p0006-b010
- 承接关系：完成架构描述后，下一节解释选择自注意力的计算与学习动机。

### 13. 4 Why Self-Attention

- 章节 ID：S4；父级：—；页码：6–7
- 覆盖状态：summarized
- 本节目的：论证自注意力在并行、长程依赖和可解释性方面的动机与边界。
- 章节摘要：本节从每层计算复杂度、可并行计算所需最少顺序操作数、长程依赖路径长度三方面比较层类型；当n小于d时自注意力更快，长序列可限制邻域但最大路径长度增为O(n/r)，并给出可解释性定性观察。 证据：S1#p0006-b013；S1#p0006-b014；S1#p0007-b001；S1#p0007-b002
- 承接关系：动机之后进入数据、硬件、优化和正则化等训练条件。

### 14. 5 Training

- 章节 ID：S5；父级：—；页码：7–8
- 覆盖状态：summarized
- 本节目的：界定实验复现所需的训练配置范围。
- 章节摘要：本节依次说明训练数据与批处理、硬件与训练日程、优化器和正则化。 证据：S1#p0007-b005

### 15. 5.1 Training Data and Batching

- 章节 ID：S5_1；父级：S5；页码：7
- 覆盖状态：summarized
- 本节目的：报告训练语料规模、子词词表和按长度批处理方式。
- 章节摘要：英德训练集约4.5 million句对、共享源目标BPE词表约37000 tokens；英法为36M句和32000 word-piece词表；每批约含25000源tokens与25000目标tokens。 证据：S1#p0007-b007

### 16. 5.2 Hardware and Schedule

- 章节 ID：S5_2；父级：S5；页码：7
- 覆盖状态：summarized
- 本节目的：报告硬件、步耗时、步数与总训练时长。
- 章节摘要：模型在一台8块NVIDIA P100 GPU的机器上训练；基础模型每步约0.4秒、共100,000步或12小时，大模型每步1.0秒、共300,000步（3.5天）。 证据：S1#p0007-b009

### 17. 5.3 Optimizer

- 章节 ID：S5_3；父级：S5；页码：7
- 覆盖状态：summarized
- 本节目的：给出优化器和学习率日程。
- 章节摘要：Adam设置为β1=0.9、β2=0.98、ϵ=10−9；学习率线性预热后按步数反平方根衰减，warmup_steps=4000。 证据：S1#p0007-b011；S1#p0007-b013

### 18. 5.4 Regularization

- 章节 ID：S5_4；父级：S5；页码：7–8
- 覆盖状态：summarized
- 本节目的：说明dropout施加位置、标签平滑及其影响。
- 章节摘要：正则化包括子层输出以及嵌入与位置编码之和上的dropout，并使用标签平滑；基础模型Pdrop=0.1、ϵls=0.1，标签平滑虽损害困惑度但提高准确率和BLEU。 证据：S1#p0008-b007
- 承接关系：训练配置之后分别报告翻译、消融和句法分析结果。

### 19. 6 Results

- 章节 ID：S6；父级：—；页码：8–10
- 覆盖状态：summarized
- 本节目的：组织主实验、消融和跨任务实验。
- 章节摘要：结果分为机器翻译、模型变体与英语成分句法分析三部分，分别评估主结果、组件重要性与跨任务泛化。 证据：S1#p0008-b012；S1#p0009-b036；S1#p0009-b038

### 20. 6.1 Machine Translation

- 章节 ID：S6_1；父级：S6；页码：8
- 覆盖状态：summarized
- 本节目的：报告翻译质量、训练成本、解码设置，并显式保留原文数值冲突。
- 章节摘要：英德大模型28.4 BLEU、较此前含集成结果高逾2.0 BLEU，训练3.5天并使用8块P100 GPU；英法正文为41.0 BLEU，与摘要的41.8不一致。推理使用检查点平均、beam size=4、α=0.6和输入长度+50的最大输出长度。 证据：S1#p0008-b012；S1#p0008-b013；S1#p0001-b011

### 21. 6.2 Model Variations

- 章节 ID：S6_2；父级：S6；页码：8–9
- 覆盖状态：summarized
- 本节目的：评估头数、维度、规模、正则化与位置编码的作用。
- 章节摘要：消融在英德newstest2013开发集评估；单头注意力比最佳设置低0.9 BLEU，且头数过多也下降；减小注意力键维度会损害质量，较大模型与dropout有益，学习式与正弦位置编码结果接近。 证据：S1#p0009-b001；S1#p0009-b036

### 22. 6.3 English Constituency Parsing

- 章节 ID：S6_3；父级：S6；页码：9–10
- 覆盖状态：summarized
- 本节目的：检验跨任务泛化并说明数据、开发/测试划分和例外结果。
- 章节摘要：为检验泛化，作者在WSJ和半监督语料上训练英语成分句法分析模型；结果显示在缺乏任务特定调参时仍具竞争力，但未超过Recurrent Neural Network Grammar。 证据：S1#p0009-b038；S1#p0010-b001；S1#p0010-b002
- 承接关系：主实验与泛化实验之后进入结论和未来工作。

### 23. 7 Conclusion

- 章节 ID：S7；父级：—；页码：10
- 覆盖状态：summarized
- 本节目的：总结贡献、翻译结论、未来工作与复现资源。
- 章节摘要：结论将Transformer概括为完全基于注意力、以多头自注意力替换递归层的序列转导模型，重申翻译训练速度和结果，并提出多模态、局部受限注意力及减少顺序生成等未来方向；同时给出代码地址。 证据：S1#p0010-b005

### 24. Acknowledgements

- 章节 ID：S_ACK；父级：—；页码：10
- 覆盖状态：not_relevant
- 省略/未解决原因：致谢仅感谢Nal Kalchbrenner和Stephan Gouws，不承载方法或实验论断；保留章节节点但不展开科学笔记。

### 25. References

- 章节 ID：S_REF；父级：—；页码：10–12
- 覆盖状态：not_relevant
- 省略/未解决原因：参考文献为引文书目，按任务允许保留为not_relevant；不逐条总结，且未将其当作本文实验证据。

### 26. Attention Visualizations

- 章节 ID：S_ATTN_VIS；父级：—；页码：13–15
- 覆盖状态：summarized
- 本节目的：以图注对应的定性示例补充自注意力可解释性论证。
- 章节摘要：注意力可视化附录给出长距离依赖、指代消解与句法结构相关行为示例，展示不同注意力头的差异化表现。 证据：S1#p0013-b033；S1#p0014-b054；S1#p0015-b056

## 知识点清单

| ID | 术语与别名 | 类型 | 原子知识点 | 成立条件 | 证据 | 标签 |
|---|---|---|---|---|---|---|
| K1 | Self-attention；intra-attention、自注意力 | concept | 自注意力关联同一序列中的不同位置，以计算该序列的表示。 | 单个序列内部的位置关系；区别于编码器—解码器注意力。 | S1#p0002-b007 | attention、representation |
| K2 | Auto-regressive sequence transduction；自回归序列转导 | concept | 编码器把输入符号表示映射为连续表示，解码器逐步生成输出，并在下一步把此前生成的符号作为额外输入。 | 采用编码器—解码器结构的序列转导模型。 | S1#p0002-b011 | encoder-decoder、autoregressive |
| K3 | Scaled Dot-Product Attention；缩放点积注意力 | method | 缩放点积注意力计算QK的转置点积，除以√dk后经softmax得到权重，再乘V得到输出。 | 查询与键维度为dk，值维度为dv；批量矩阵形式为Attention(Q,K,V)。 | S1#p0004-b005 | attention、softmax、matrix |
| K4 | Scaling for large key dimensions；大键维度缩放 | condition | 作者推测较大的dk会使点积幅值增大，把softmax推入梯度极小的区域，因此用缩放抵消该效应。 | 针对未缩放点积注意力；这是作者给出的机制解释。 | S1#p0004-b007 | gradient、softmax、scaling |
| K5 | Multi-Head Attention configuration；多头注意力配置 | method | 基本配置使用h=8个头，每头dk=dv=dmodel/h=64。 | 此处为论文基本配置，不能把该头数无条件套用到所有模型变体。 | S1#p0005-b002 | multi-head、dimension、complexity |
| K6 | Three applications of attention；三种注意力应用 | method | Transformer分别使用编码器—解码器注意力、编码器自注意力和带非法连接掩码的解码器自注意力。 | 三种用途的Q/K/V来源及可见位置范围不同。 | S1#p0005-b004 | encoder、decoder、masking |
| K7 | Position-wise Feed-Forward Network；逐位置前馈网络、FFN | method | 基础模型FFN对每个位置分别且相同地应用两次线性变换与ReLU，输入输出维度dmodel=512、内层维度dff=2048。 | 跨位置共享变换但不同层参数不同；维度指基础模型。 | S1#p0005-b006；S1#p0005-b008 | feed-forward、ReLU、position-wise |
| K8 | Embedding and pre-softmax weight sharing；嵌入与softmax前权重共享 | method | 两个嵌入层与pre-softmax线性变换共享同一权重矩阵，嵌入层还将这些权重乘以√dmodel。 | 论文所述Transformer嵌入与输出投影方案。 | S1#p0005-b010 | embedding、weight-sharing、softmax |
| K9 | Sinusoidal positional encoding；正弦位置编码 | method | 位置编码与输入嵌入同维并相加，采用不同频率的正弦和余弦函数，波长从2π到10000·2π几何变化。 | 无递归、无卷积的Transformer正弦位置编码方案。 | S1#p0006-b009 | position、sinusoid、sequence-order |
| K10 | Self-attention complexity condition；自注意力复杂度条件 | condition | 当序列长度n小于表示维度d时，自注意力层在计算复杂度上快于递归层；自注意力以常数顺序操作连接所有位置，而递归层需要O(n)次。 | 比较每层复杂度和最少顺序操作数；不是对所有序列长度与实现的运行时保证。 | S1#p0006-b014；S1#p0007-b001 | complexity、parallelism、long-range |
| K11 | Restricted self-attention trade-off；受限自注意力权衡 | limitation | 对很长序列，可仅关注以输出位置为中心、大小为r的邻域，但最大路径长度增至O(n/r)；作者将其留作未来工作。 | 针对很长序列的受限自注意力设想，并非本文已完成的主模型实验。 | S1#p0007-b001 | restricted-attention、path-length、future-work |
| K12 | Warmup and inverse-square-root schedule；预热与反平方根衰减 | method | 学习率先在warmup_steps内线性增加，随后按步数平方根的倒数下降；论文设置warmup_steps=4000。 | Transformer训练的Adam学习率日程。 | S1#p0007-b011；S1#p0007-b013 | Adam、learning-rate、warmup |
| K13 | Label smoothing effect；标签平滑影响 | finding | 标签平滑使模型更不确定、损害困惑度，但提高准确率和BLEU。 | 论文训练期间的标签平滑观察，不能脱离任务与指标解释。 | S1#p0008-b007 | regularization、perplexity、BLEU |
| K14 | Parsing generalization with an exception；句法分析泛化及例外 | finding | 英语成分句法分析中，Transformer在缺乏任务特定调参时仍优于除Recurrent Neural Network Grammar外的此前报告模型。 | WSJ-only与半监督设置的论文报告结果；保留明确例外，不概括为超过所有模型。 | S1#p0010-b002 | parsing、generalization、exception |
| K15 | Attention-head ablation；注意力头消融 | finding | 在英德newstest2013开发集、保持计算量不变的头数消融中，单头注意力比最佳设置低0.9 BLEU，头数过多也会降低质量。 | 表3头数/键值维度变体；使用beam search且无检查点平均。 | S1#p0009-b001；S1#p0009-b036 | ablation、attention-heads、BLEU |
| K16 | Attention key-size ablation；注意力键维度消融 | finding | 降低注意力键维度dk会损害模型质量，作者据此推测更复杂的兼容性函数可能有益。 | 表3键维度变体；后一部分是作者推测而非已验证替代方法。 | S1#p0009-b036 | ablation、key-dimension、compatibility |
| K17 | Learned versus sinusoidal positions；学习式与正弦位置表示比较 | finding | 在模型变体实验中，学习式位置嵌入与正弦位置编码取得几乎相同结果。 | 英德开发集消融；不等同于证明所有任务或序列长度上等价。 | S1#p0009-b036；S1#p0006-b010 | positional-encoding、ablation |
| K18 | Attention interpretability observations；注意力可解释性观察 | finding | 注意力分布的定性可视化显示，不同头可呈现不同任务行为，部分头表现出与句法和语义结构相关的行为。 | 正文与附录图注中的定性示例，不构成普遍可解释性的定量证明。 | S1#p0007-b002；S1#p0013-b033；S1#p0014-b054；S1#p0015-b056 | visualization、interpretability、syntax |
| K19 | English-to-French BLEU discrepancy；英法BLEU文内差异 | conflict | 同一PDF中，英法Transformer(big) BLEU在摘要和表2为41.8，在机器翻译正文为41.0；应回查原表与正文而非静默改值。 | 仅记录该随附PDF内部的数值不一致，不推断哪一个值正确。 | S1#p0001-b011；S1#p0008-b001；S1#p0008-b003；S1#p0008-b012 | BLEU、conflict、English-French |

## 限制、冲突与未报告

- **F2**：随附PDF的摘要与表2报告英法41.8 BLEU，而机器翻译正文报告41.0 BLEU；无法仅凭该文内部材料判定应改为哪一个值。；范围/接管：英文—法文Transformer(big) BLEU；相关位置均保留并回链。
- **VISUAL_CAPTIONS**：本示例依据既有文本索引；注意力可视化附录按图注概括，未把图像像素作为独立视觉证据。；范围/接管：物理PDF第13–15页的图3–5；限制对注意力连线和颜色的独立判读，不影响文本摘录与数值回链。
- **R5_ACCESS**：按不使用网络的要求，未验证原文代码仓库的当前可访问性、依赖版本或提交哈希。；范围/接管：复现资源仅证明原文给出了代码地址，不证明当前环境可直接复现。

## 检索与复用

- 检索标签：Adam、BLEU、English-French、ReLU、ablation、attention、attention-heads、autoregressive、compatibility、complexity、conflict、decoder、dimension、embedding、encoder、encoder-decoder、exception、feed-forward、future-work、generalization、gradient、interpretability、key-dimension、learning-rate、long-range、masking、matrix、multi-head、parallelism、parsing、path-length、perplexity、position、position-wise、positional-encoding、regularization、representation、restricted-attention、scaling、sequence-order、sinusoid、softmax、syntax、visualization、warmup、weight-sharing
- 可复用数据、方法与结论：见论文卡片及带锚点的知识点；复用时须连同成立条件与限制一起引用。
- 待核问题：见“限制、冲突与未报告”和来源台账中的视觉证据。

## 来源台账

| Evidence ID | 页块 | PDF页 | 章节 | 定位 | 类型 | 短原文摘录 | 支持条目 |
|---|---|---|---|---|---|---|---|
| E_ABSTRACT | S1#p0001-b011 | 1 | Abstract | 物理PDF第1页，摘要全文 | text | The dominant sequence transduction models are based on complex recurrent or<br>convolutional neural networks that include an encoder and a decoder. The best<br>performing models also connect the encoder and decoder through an attention<br>mechanism. We propose a new simple network architecture, the Transformer,<br>based solely on attention mechanisms, dispensing with recurrence and convolutions<br>entirely. Experiments on two machine translation tasks show these models to<br>be superior in quality while being more parallelizable and requiring significantly<br>less time to train. Our model achieves 28.4 BLEU on the WMT 2014 Englishto-German translation task, improving over the existing best results, including<br>ensembles, by over 2 BLEU. On the WMT 2014 English-to-French translation task,<br>our model establishes a new single-model state-of-the-art BLEU score of 41.8 after<br>training for 3.5 days on eight GPUs, a small fraction of the training costs of the<br>best models from the literature. We show that the Transformer generalizes well to<br>other tasks by applying it successfully to English constituency parsing both with<br>large and limited training data. | F1、F2、K19、S_ABSTRACT、S6_1 |
| E_INTRO_SEQ | S1#p0002-b003 | 2 | 1 Introduction | 物理PDF第2页，递归计算局限性段落 | text | Recurrent models typically factor computation along the symbol positions of the input and output<br>sequences. Aligning the positions to steps in computation time, they generate a sequence of hidden<br>states ht , as a function of the previous hidden state ht−1 and the input for position t. This inherently<br>sequential nature precludes parallelization within training examples, which becomes critical at longer<br>sequence lengths, as memory constraints limit batching across examples. Recent work has achieved<br>significant improvements in computational efficiency through factorization tricks [21] and conditional<br>computation [32], while also improving model performance in case of the latter. The fundamental<br>constraint of sequential computation, however, remains. | G1、S1 |
| E_INTRO_PROPOSAL | S1#p0002-b004 | 2 | 1 Introduction | 物理PDF第2页，注意力背景与Transformer提出段落 | text | Attention mechanisms have become an integral part of compelling sequence modeling and transduction models in various tasks, allowing modeling of dependencies without regard to their distance in<br>the input or output sequences [2, 19]. In all but a few cases [27], however, such attention mechanisms<br>are used in conjunction with a recurrent network.<br>In this work we propose the Transformer, a model architecture eschewing recurrence and instead<br>relying entirely on an attention mechanism to draw global dependencies between input and output.<br>The Transformer allows for significantly more parallelization and can reach a new state of the art in<br>translation quality after being trained for as little as twelve hours on eight P100 GPUs. | Q1、G2、S1 |
| E_BACKGROUND | S1#p0002-b007 | 2 | 2 Background | 物理PDF第2页，卷积模型、有效分辨率与自注意力定义段落 | text | The goal of reducing sequential computation also forms the foundation of the Extended Neural GPU<br>[16], ByteNet [18] and ConvS2S [9], all of which use convolutional neural networks as basic building<br>block, computing hidden representations in parallel for all input and output positions. In these models,<br>the number of operations required to relate signals from two arbitrary input or output positions grows<br>in the distance between positions, linearly for ConvS2S and logarithmically for ByteNet. This makes<br>it more difficult to learn dependencies between distant positions [12]. In the Transformer this is<br>reduced to a constant number of operations, albeit at the cost of reduced effective resolution due<br>to averaging attention-weighted positions, an effect we counteract with Multi-Head Attention as<br>described in section 3.2.<br>Self-attention, sometimes called intra-attention is an attention mechanism relating different positions<br>of a single sequence in order to compute a representation of the sequence. Self-attention has been<br>used successfully in a variety of tasks including reading comprehension, abstractive summarization, | L1、K1、S2 |
| E_FIRST | S1#p0002-b008 | 2 | 2 Background | 物理PDF第2页，作者关于首个完全依赖自注意力转导模型的限定陈述 | text | To the best of our knowledge, however, the Transformer is the first transduction model relying<br>entirely on self-attention to compute representations of its input and output without using sequencealigned RNNs or convolution. | G3、S2 |
| E_ENCODER_DECODER | S1#p0002-b011 | 2 | 3 Model Architecture | 物理PDF第2页，编码器—解码器及自回归生成定义 | text | Most competitive neural sequence transduction models have an encoder-decoder structure [5, 2, 35].<br>Here, the encoder maps an input sequence of symbol representations (x1 , ..., xn ) to a sequence<br>of continuous representations z = (z1 , ..., zn ). Given z, the decoder then generates an output<br>sequence (y1 , ..., ym ) of symbols one element at a time. At each step the model is auto-regressive<br>[10], consuming the previously generated symbols as additional input when generating the next. | K2、S3 |
| E_ARCH | S1#p0003-b001 | 3 | 3 Model Architecture | 物理PDF第3页，图1图注及总体架构段落 | text | The Transformer follows this overall architecture using stacked self-attention and point-wise, fully<br>connected layers for both the encoder and decoder, shown in the left and right halves of Figure 1,<br>respectively. | S3 |
| E_STACKS | S1#p0003-b003 | 3 | 3 Model Architecture / 3.1 Encoder and Decoder Stacks | 物理PDF第3页，编码器/解码器层、残差连接和维度段落 | text | Encoder: The encoder is composed of a stack of N = 6 identical layers. Each layer has two<br>sub-layers. The first is a multi-head self-attention mechanism, and the second is a simple, positionwise fully connected feed-forward network. We employ a residual connection [11] around each of<br>the two sub-layers, followed by layer normalization [1]. That is, the output of each sub-layer is<br>LayerNorm(x + Sublayer(x)), where Sublayer(x) is the function implemented by the sub-layer<br>itself. To facilitate these residual connections, all sub-layers in the model, as well as the embedding<br>layers, produce outputs of dimension dmodel = 512.<br>Decoder: The decoder is also composed of a stack of N = 6 identical layers. In addition to the two<br>sub-layers in each encoder layer, the decoder inserts a third sub-layer, which performs multi-head<br>attention over the output of the encoder stack. Similar to the encoder, we employ residual connections<br>around each of the sub-layers, followed by layer normalization. We also modify the self-attention<br>sub-layer in the decoder stack to prevent positions from attending to subsequent positions. | M1、S3_1 |
| E_MASK | S1#p0003-b004 | 3 | 3 Model Architecture / 3.1 Encoder and Decoder Stacks | 物理PDF第3页，解码器掩码和输出偏移续段 | text | masking, combined with fact that the output embeddings are offset by one position, ensures that the<br>predictions for position i can depend only on the known outputs at positions less than i. | M1、S3_1 |
| E_ATT_DEF1 | S1#p0003-b006 | 3 | 3 Model Architecture / 3.2 Attention | 物理PDF第3页，注意力函数定义前半段 | text | An attention function can be described as mapping a query and a set of key-value pairs to an output,<br>where the query, keys, values, and output are all vectors. The output is computed as a weighted sum | S3_2 |
| E_ATT_DEF2 | S1#p0004-b003 | 4 | 3 Model Architecture / 3.2 Attention | 物理PDF第4页，注意力函数定义续段 | text | of the values, where the weight assigned to each value is computed by a compatibility function of the<br>query with the corresponding key. | S3_2 |
| E_SCALED | S1#p0004-b005 | 4 | 3 Model Architecture / 3.2 Attention / 3.2.1 Scaled Dot-Product Attention | 物理PDF第4页，缩放点积注意力定义与公式(1) | text | We call our particular attention "Scaled Dot-Product Attention" (Figure 2). The input consists of<br>queries and keys of dimension dk , and<br>√ values of dimension dv . We compute the dot products of the<br>query with all keys, divide each by dk , and apply a softmax function to obtain the weights on the<br>values.<br>In practice, we compute the attention function on a set of queries simultaneously, packed together<br>into a matrix Q. The keys and values are also packed together into matrices K and V . We compute<br>the matrix of outputs as:<br>QK T<br>Attention(Q, K, V ) = softmax( √ )V<br>dk | M2、K3、S3_2_1 |
| E_SCALE_MOT | S1#p0004-b007 | 4 | 3 Model Architecture / 3.2 Attention / 3.2.1 Scaled Dot-Product Attention | 物理PDF第4页，点积缩放动机及与加性注意力比较 | text | The two most commonly used attention functions are additive attention [2], and dot-product (multiplicative) attention. Dot-product attention is identical to our algorithm, except for the scaling factor<br>of √1d . Additive attention computes the compatibility function using a feed-forward network with<br>k<br>a single hidden layer. While the two are similar in theoretical complexity, dot-product attention is<br>much faster and more space-efficient in practice, since it can be implemented using highly optimized<br>matrix multiplication code.<br>While for small values of dk the two mechanisms perform similarly, additive attention outperforms<br>dot product attention without scaling for larger values of dk [3]. We suspect that for large values of<br>dk , the dot products grow large in magnitude, pushing the softmax function into regions where it has<br>extremely small gradients 4 . To counteract this effect, we scale the dot products by √1d .<br>k | K4、S3_2_1 |
| E_MULTI_PROJ | S1#p0004-b010 | 4 | 3 Model Architecture / 3.2 Attention / 3.2.2 Multi-Head Attention | 物理PDF第4页，多头投影与并行注意力段落 | text | Instead of performing a single attention function with dmodel -dimensional keys, values and queries,<br>we found it beneficial to linearly project the queries, keys and values h times with different, learned<br>linear projections to dk , dk and dv dimensions, respectively. On each of these projected versions of<br>queries, keys and values we then perform the attention function in parallel, yielding dv -dimensional<br>4 | M3、S3_2_2 |
| E_MULTI_OUT | S1#p0005-b001 | 5 | 3 Model Architecture / 3.2 Attention / 3.2.2 Multi-Head Attention | 物理PDF第5页，多头输出拼接、作用及公式续段 | text | output values. These are concatenated and once again projected, resulting in the final values, as<br>depicted in Figure 2.<br>Multi-head attention allows the model to jointly attend to information from different representation<br>subspaces at different positions. With a single attention head, averaging inhibits this.<br>MultiHead(Q, K, V ) = Concat(head1 , ..., headh )W O<br>where headi = Attention(QWiQ , KWiK , V WiV ) | M3、S3_2_2 |
| E_HEAD_CONFIG | S1#p0005-b002 | 5 | 3 Model Architecture / 3.2 Attention / 3.2.2 Multi-Head Attention | 物理PDF第5页，头数与各头维度 | text | In this work we employ h = 8 parallel attention layers, or heads. For each of these we use<br>dk = dv = dmodel /h = 64 | M3、K5、S3_2_2 |
| E_ATT_USES | S1#p0005-b004 | 5 | 3 Model Architecture / 3.2 Attention / 3.2.3 Applications of Attention in our Model | 物理PDF第5页，三类注意力应用及解码器非法连接掩码 | text | The Transformer uses multi-head attention in three different ways:<br>• In "encoder-decoder attention" layers, the queries come from the previous decoder layer,<br>and the memory keys and values come from the output of the encoder. This allows every<br>position in the decoder to attend over all positions in the input sequence. This mimics the<br>typical encoder-decoder attention mechanisms in sequence-to-sequence models such as<br>[38, 2, 9].<br>• The encoder contains self-attention layers. In a self-attention layer all of the keys, values<br>and queries come from the same place, in this case, the output of the previous layer in the<br>encoder. Each position in the encoder can attend to all positions in the previous layer of the<br>encoder.<br>• Similarly, self-attention layers in the decoder allow each position in the decoder to attend to<br>all positions in the decoder up to and including that position. We need to prevent leftward<br>information flow in the decoder to preserve the auto-regressive property. We implement this<br>inside of scaled dot-product attention by masking out (setting to −∞) all values in the input<br>of the softmax which correspond to illegal connections. See Figure 2. | M4、K6、S3_2_3 |
| E_FFN | S1#p0005-b006 | 5 | 3 Model Architecture / 3.3 Position-wise Feed-Forward Networks | 物理PDF第5页，逐位置前馈网络定义与公式(2) | text | In addition to attention sub-layers, each of the layers in our encoder and decoder contains a fully<br>connected feed-forward network, which is applied to each position separately and identically. This<br>consists of two linear transformations with a ReLU activation in between.<br>FFN(x) = max(0, xW1 + b1 )W2 + b2 | M5、K7、S3_3 |
| E_FFN_DIM | S1#p0005-b008 | 5 | 3 Model Architecture / 3.3 Position-wise Feed-Forward Networks | 物理PDF第5页，跨位置/层参数关系与基础模型维度 | text | While the linear transformations are the same across different positions, they use different parameters<br>from layer to layer. Another way of describing this is as two convolutions with kernel size 1.<br>The dimensionality of input and output is dmodel = 512, and the inner-layer has dimensionality<br>df f = 2048 | M5、K7、S3_3 |
| E_EMBED | S1#p0005-b010 | 5 | 3 Model Architecture / 3.4 Embeddings and Softmax | 物理PDF第5页，嵌入、pre-softmax权重共享及缩放 | text | Similarly to other sequence transduction models, we use learned embeddings to convert the input<br>tokens and output tokens to vectors of dimension dmodel . We also use the usual learned linear transformation and softmax function to convert the decoder output to predicted next-token probabilities. In<br>our model, we share the same weight matrix between the two embedding layers and the pre-softmax<br>√<br>linear transformation, similar to [30]. In the embedding layers, we multiply those weights by dmodel . | M6、K8、S3_4 |
| E_POSITION | S1#p0006-b009 | 6 | 3 Model Architecture / 3.5 Positional Encoding | 物理PDF第6页，正弦/余弦位置编码、公式和相对位置动机 | text | Since our model contains no recurrence and no convolution, in order for the model to make use of the<br>order of the sequence, we must inject some information about the relative or absolute position of the<br>tokens in the sequence. To this end, we add "positional encodings" to the input embeddings at the<br>bottoms of the encoder and decoder stacks. The positional encodings have the same dimension dmodel<br>as the embeddings, so that the two can be summed. There are many choices of positional encodings,<br>learned and fixed [9].<br>In this work, we use sine and cosine functions of different frequencies:<br>P E(pos,2i) = sin(pos/100002i/dmodel )<br>P E(pos,2i+1) = cos(pos/100002i/dmodel )<br>where pos is the position and i is the dimension. That is, each dimension of the positional encoding<br>corresponds to a sinusoid. The wavelengths form a geometric progression from 2π to 10000 · 2π. We<br>chose this function because we hypothesized it would allow the model to easily learn to attend by<br>relative positions, since for any fixed offset k, P Epos+k can be represented as a linear function of<br>P Epos .<br>We also experimented with using learned positional embeddings [9] instead, and found that the two | M7、K9、S3_5 |
| E_POSITION_CHOICE | S1#p0006-b010 | 6 | 3 Model Architecture / 3.5 Positional Encoding | 物理PDF第6页，学习式位置嵌入比较及正弦方案选择 | text | versions produced nearly identical results (see Table 3 row (E)). We chose the sinusoidal version<br>because it may allow the model to extrapolate to sequence lengths longer than the ones encountered<br>during training. | M7、K17、S3_5 |
| E_WHY_CRITERIA | S1#p0006-b013 | 6 | 4 Why Self-Attention | 物理PDF第6页，自注意力的三项比较标准 | text | In this section we compare various aspects of self-attention layers to the recurrent and convolutional layers commonly used for mapping one variable-length sequence of symbol representations<br>(x1 , ..., xn ) to another sequence of equal length (z1 , ..., zn ), with xi , zi ∈ Rd , such as a hidden<br>layer in a typical sequence transduction encoder or decoder. Motivating our use of self-attention we<br>consider three desiderata.<br>One is the total computational complexity per layer. Another is the amount of computation that can<br>be parallelized, as measured by the minimum number of sequential operations required.<br>The third is the path length between long-range dependencies in the network. Learning long-range<br>dependencies is a key challenge in many sequence transduction tasks. One key factor affecting the<br>ability to learn such dependencies is the length of the paths forward and backward signals have to<br>traverse in the network. The shorter these paths between any combination of positions in the input<br>and output sequences, the easier it is to learn long-range dependencies [12]. Hence we also compare<br>the maximum path length between any two input and output positions in networks composed of the | S4 |
| E_COMPLEXITY | S1#p0006-b014 | 6 | 4 Why Self-Attention | 物理PDF第6页，顺序操作数与计算复杂度比较前半段 | text | different layer types.<br>As noted in Table 1, a self-attention layer connects all positions with a constant number of sequentially<br>executed operations, whereas a recurrent layer requires O(n) sequential operations. In terms of<br>computational complexity, self-attention layers are faster than recurrent layers when the sequence<br>6 | K10、S4 |
| E_CONDITION | S1#p0007-b001 | 7 | 4 Why Self-Attention | 物理PDF第7页，n小于d的适用条件与受限自注意力权衡 | text | length n is smaller than the representation dimensionality d, which is most often the case with<br>sentence representations used by state-of-the-art models in machine translations, such as word-piece<br>[38] and byte-pair [31] representations. To improve computational performance for tasks involving<br>very long sequences, self-attention could be restricted to considering only a neighborhood of size r in<br>the input sequence centered around the respective output position. This would increase the maximum<br>path length to O(n/r). We plan to investigate this approach further in future work. | L2、K10、K11、S4 |
| E_INTERPRET | S1#p0007-b002 | 7 | 4 Why Self-Attention | 物理PDF第7页，注意力可解释性定性观察 | text | As side benefit, self-attention could yield more interpretable models. We inspect attention distributions<br>from our models and present and discuss examples in the appendix. Not only do individual attention<br>heads clearly learn to perform different tasks, many appear to exhibit behavior related to the syntactic<br>and semantic structure of the sentences. | K18、S4 |
| E_TRAIN_INTRO | S1#p0007-b005 | 7 | 5 Training | 物理PDF第7页，训练章节范围句 | text | This section describes the training regime for our models. | S5 |
| E_DATA | S1#p0007-b007 | 7 | 5 Training / 5.1 Training Data and Batching | 物理PDF第7页，WMT训练数据、词表与批处理 | text | We trained on the standard WMT 2014 English-German dataset consisting of about 4.5 million<br>sentence pairs. Sentences were encoded using byte-pair encoding [3], which has a shared sourcetarget vocabulary of about 37000 tokens. For English-French, we used the significantly larger WMT<br>2014 English-French dataset consisting of 36M sentences and split tokens into a 32000 word-piece<br>vocabulary [38]. Sentence pairs were batched together by approximate sequence length. Each training<br>batch contained a set of sentence pairs containing approximately 25000 source tokens and 25000<br>target tokens. | D1、R1、S5_1 |
| E_HARDWARE | S1#p0007-b009 | 7 | 5 Training / 5.2 Hardware and Schedule | 物理PDF第7页，硬件、基础/大模型步数与训练时长 | text | We trained our models on one machine with 8 NVIDIA P100 GPUs. For our base models using<br>the hyperparameters described throughout the paper, each training step took about 0.4 seconds. We<br>trained the base models for a total of 100,000 steps or 12 hours. For our big models,(described on the<br>bottom line of table 3), step time was 1.0 seconds. The big models were trained for 300,000 steps<br>(3.5 days). | R2、S5_2 |
| E_OPTIMIZER | S1#p0007-b011 | 7 | 5 Training / 5.3 Optimizer | 物理PDF第7页，Adam超参与学习率公式(3) | text | We used the Adam optimizer [20] with β1 = 0.9, β2 = 0.98 and ϵ = 10−9 . We varied the learning<br>rate over the course of training, according to the formula:<br>−0.5<br>lrate = d−0.5<br>, step_num · warmup_steps−1.5 )<br>model · min(step_num | M8、R3、K12、S5_3 |
| E_WARMUP | S1#p0007-b013 | 7 | 5 Training / 5.3 Optimizer | 物理PDF第7页，学习率预热、衰减及预热步数 | text | This corresponds to increasing the learning rate linearly for the first warmup_steps training steps,<br>and decreasing it thereafter proportionally to the inverse square root of the step number. We used<br>warmup_steps = 4000 | M8、R3、K12、S5_3 |
| E_REG | S1#p0008-b007 | 8 | 5 Training / 5.4 Regularization | 物理PDF第8页，残差dropout、嵌入/位置编码dropout和标签平滑 | text | Residual Dropout We apply dropout [33] to the output of each sub-layer, before it is added to the<br>sub-layer input and normalized. In addition, we apply dropout to the sums of the embeddings and the<br>positional encodings in both the encoder and decoder stacks. For the base model, we use a rate of<br>Pdrop = 0.1.<br>Label Smoothing During training, we employed label smoothing of value ϵls = 0.1 [36]. This<br>hurts perplexity, as the model learns to be more unsure, but improves accuracy and BLEU score. | M9、R3、K13、S5_4 |
| E_TABLE2_MODELS | S1#p0008-b001 | 8 | 6 Results / 6.1 Machine Translation | 物理PDF第8页，表2标题、newstest2014测试集和模型行 | text | Table 2: The Transformer achieves better BLEU scores than previous state-of-the-art models on the<br>English-to-German and English-to-French newstest2014 tests at a fraction of the training cost.<br>Model<br>ByteNet [18]<br>Deep-Att + PosUnk [39]<br>GNMT + RL [38]<br>ConvS2S [9]<br>MoE [32]<br>Deep-Att + PosUnk Ensemble [39]<br>GNMT + RL Ensemble [38]<br>ConvS2S Ensemble [9]<br>Transformer (base model)<br>Transformer (big) | D3、F1、F2、R1、K19 |
| E_TABLE2_ENFR | S1#p0008-b003 | 8 | 6 Results / 6.1 Machine Translation | 物理PDF第8页，表2英文—法文BLEU列 | text | EN-FR<br>39.2<br>39.92<br>40.46<br>40.56<br>40.4<br>41.16<br>41.29<br>38.1<br>41.8 | F2、K19 |
| E_MT_RESULTS | S1#p0008-b012 | 8 | 6 Results / 6.1 Machine Translation | 物理PDF第8页，英德/英法主结果与检查点平均、beam search参数 | text | On the WMT 2014 English-to-German translation task, the big transformer model (Transformer (big)<br>in Table 2) outperforms the best previously reported models (including ensembles) by more than 2.0<br>BLEU, establishing a new state-of-the-art BLEU score of 28.4. The configuration of this model is<br>listed in the bottom line of Table 3. Training took 3.5 days on 8 P100 GPUs. Even our base model<br>surpasses all previously published models and ensembles, at a fraction of the training cost of any of<br>the competitive models.<br>On the WMT 2014 English-to-French translation task, our big model achieves a BLEU score of 41.0,<br>outperforming all of the previously published single models, at less than 1/4 the training cost of the<br>previous state-of-the-art model. The Transformer (big) model trained for English-to-French used<br>dropout rate Pdrop = 0.1, instead of 0.3.<br>For the base models, we used a single model obtained by averaging the last 5 checkpoints, which<br>were written at 10-minute intervals. For the big models, we averaged the last 20 checkpoints. We<br>used beam search with a beam size of 4 and length penalty α = 0.6 [38]. These hyperparameters | F1、F2、R4、K19、S6、S6_1 |
| E_MT_INFER | S1#p0008-b013 | 8 | 6 Results / 6.1 Machine Translation | 物理PDF第8页，开发集选参及最大输出长度 | text | were chosen after experimentation on the development set. We set the maximum output length during<br>inference to input length + 50, but terminate early when possible [38]. | R4、S6_1 |
| E_TABLE3_CAP | S1#p0009-b001 | 9 | 6 Results / 6.2 Model Variations | 物理PDF第9页，表3标题与newstest2013开发集口径 | text | Table 3: Variations on the Transformer architecture. Unlisted values are identical to those of the base<br>model. All metrics are on the English-to-German translation development set, newstest2013 | D3、R1、K15、S6_2 |
| E_VARIATIONS | S1#p0009-b036 | 9 | 6 Results / 6.2 Model Variations | 物理PDF第9页，头数、键维度、模型规模、dropout和位置编码消融 | text | development set, newstest2013. We used beam search as described in the previous section, but no<br>checkpoint averaging. We present these results in Table 3.<br>In Table 3 rows (A), we vary the number of attention heads and the attention key and value dimensions,<br>keeping the amount of computation constant, as described in Section 3.2.2. While single-head<br>attention is 0.9 BLEU worse than the best setting, quality also drops off with too many heads.<br>In Table 3 rows (B), we observe that reducing the attention key size dk hurts model quality. This<br>suggests that determining compatibility is not easy and that a more sophisticated compatibility<br>function than dot product may be beneficial. We further observe in rows (C) and (D) that, as expected,<br>bigger models are better, and dropout is very helpful in avoiding over-fitting. In row (E) we replace our<br>sinusoidal positional encoding with learned positional embeddings [9], and observe nearly identical<br>results to the base model. | F4、K15、K16、K17、S6、S6_2 |
| E_PARSE_DATA | S1#p0009-b038 | 9 | 6 Results / 6.3 English Constituency Parsing | 物理PDF第9页，句法分析模型、训练语料、词表与Section 22开发集 | text | To evaluate if the Transformer can generalize to other tasks we performed experiments on English<br>constituency parsing. This task presents specific challenges: the output is subject to strong structural<br>constraints and is significantly longer than the input. Furthermore, RNN sequence-to-sequence<br>models have not been able to attain state-of-the-art results in small-data regimes [37].<br>We trained a 4-layer transformer with dmodel = 1024 on the Wall Street Journal (WSJ) portion of the<br>Penn Treebank [25], about 40K training sentences. We also trained it in a semi-supervised setting,<br>using the larger high-confidence and BerkleyParser corpora from with approximately 17M sentences<br>[37]. We used a vocabulary of 16K tokens for the WSJ only setting and a vocabulary of 32K tokens<br>for the semi-supervised setting.<br>We performed only a small number of experiments to select the dropout, both attention and residual<br>(section 5.4), learning rates and beam size on the Section 22 development set, all other parameters<br>remained unchanged from the English-to-German base translation model. | D2、D4、I1、S6、S6_3 |
| E_PARSE_TABLE | S1#p0010-b001 | 10 | 6 Results / 6.3 English Constituency Parsing | 物理PDF第10页，表4及WSJ Section 23 F1结果 | text | Table 4: The Transformer generalizes well to English constituency parsing (Results are on Section 23<br>of WSJ)<br>Parser<br>Training<br>WSJ 23 F1<br>Vinyals & Kaiser el al. (2014) [37] WSJ only, discriminative<br>88.3<br>Petrov et al. (2006) [29]<br>WSJ only, discriminative<br>90.4<br>Zhu et al. (2013) [40]<br>WSJ only, discriminative<br>90.4<br>WSJ only, discriminative<br>91.7<br>Dyer et al. (2016) [8]<br>Transformer (4 layers)<br>WSJ only, discriminative<br>91.3<br>Zhu et al. (2013) [40]<br>semi-supervised<br>91.3<br>Huang & Harper (2009) [14]<br>semi-supervised<br>91.3<br>McClosky et al. (2006) [26]<br>semi-supervised<br>92.1<br>Vinyals & Kaiser el al. (2014) [37]<br>semi-supervised<br>92.1<br>Transformer (4 layers)<br>semi-supervised<br>92.7<br>Luong et al. (2015) [23]<br>multi-task<br>93.0<br>Dyer et al. (2016) [8]<br>generative<br>93.3 | D4、F3、S6_3 |
| E_PARSE_RESULT | S1#p0010-b002 | 10 | 6 Results / 6.3 English Constituency Parsing | 物理PDF第10页，句法分析推理参数、结果与例外模型 | text | increased the maximum output length to input length + 300. We used a beam size of 21 and α = 0.3<br>for both WSJ only and the semi-supervised setting.<br>Our results in Table 4 show that despite the lack of task-specific tuning our model performs surprisingly well, yielding better results than all previously reported models with the exception of the<br>Recurrent Neural Network Grammar [8].<br>In contrast to RNN sequence-to-sequence models [37], the Transformer outperforms the BerkeleyParser [29] even when training only on the WSJ training set of 40K sentences. | F3、I1、K14、S6_3 |
| E_CONCLUSION | S1#p0010-b005 | 10 | 7 Conclusion | 物理PDF第10页，结论、未来工作与代码地址 | text | In this work, we presented the Transformer, the first sequence transduction model based entirely on<br>attention, replacing the recurrent layers most commonly used in encoder-decoder architectures with<br>multi-headed self-attention.<br>For translation tasks, the Transformer can be trained significantly faster than architectures based<br>on recurrent or convolutional layers. On both WMT 2014 English-to-German and WMT 2014<br>English-to-French translation tasks, we achieve a new state of the art. In the former task our best<br>model outperforms even all previously reported ensembles.<br>We are excited about the future of attention-based models and plan to apply them to other tasks. We<br>plan to extend the Transformer to problems involving input and output modalities other than text and<br>to investigate local, restricted attention mechanisms to efficiently handle large inputs and outputs<br>such as images, audio and video. Making generation less sequential is another research goals of ours.<br>The code we used to train and evaluate our models is available at https://github.com/<br>tensorflow/tensor2tensor. | C1、C2、R5、S7 |
| E_FIG3 | S1#p0013-b033 | 13 | Attention Visualizations | 物理PDF第13页，图3长距离依赖图注 | text | Figure 3: An example of the attention mechanism following long-distance dependencies in the<br>encoder self-attention in layer 5 of 6. Many of the attention heads attend to a distant dependency of<br>the verb ‘making’, completing the phrase ‘making...more difficult’. Attentions here shown only for<br>the word ‘making’. Different colors represent different heads. Best viewed in color. | K18、S_ATTN_VIS |
| E_FIG4 | S1#p0014-b054 | 14 | Attention Visualizations | 物理PDF第14页，图4指代消解图注 | text | Figure 4: Two attention heads, also in layer 5 of 6, apparently involved in anaphora resolution. Top:<br>Full attentions for head 5. Bottom: Isolated attentions from just the word ‘its’ for attention heads 5<br>and 6. Note that the attentions are very sharp for this word. | K18、S_ATTN_VIS |
| E_FIG5 | S1#p0015-b056 | 15 | Attention Visualizations | 物理PDF第15页，图5句法结构和不同注意力头图注 | text | Figure 5: Many of the attention heads exhibit behaviour that seems related to the structure of the<br>sentence. We give two such examples above, from two different heads from the encoder self-attention<br>at layer 5 of 6. The heads clearly learned to perform different tasks. | K18、S_ATTN_VIS |

## 运行与变更

| 阶段 | 实际动作 | 原因/结果 |
|---|---|---|
| source_read | 阅读fixtures/S1-extracted.txt全文及attention-index-v2.json相关页块。 | 依据真实公开论文构建章节、卡片、知识点和逐字证据；未使用网络，未虚构论文信息。 |
| source_index | 复制既有15页294块索引，仅将顶层及documents[0].source_path从本地绝对路径改为fixtures/attention-is-all-you-need.pdf。 | 只脱敏公开示例路径；294个block的block_id、text、text_sha256与全部其他页块字段均未改变，source_sha256和extraction.text_sha256也未改变。 |
| semantic_review | 保留英法BLEU在摘要/表2与机器翻译正文之间的41.8/41.0差异，并区分训练、开发和测试数据用途。 | 不擅自修正原文，不用不相关限制句支撑发现；共享来源的摘录覆盖其支持条目的关键数值。 |
| pipeline | 使用当前work/literature-evidence-notes/scripts/paper_notes.py依次执行relink、render、audit。 | 由脚本生成supports、同步内联notes_markdown与notes.md，并保存audit.json；未修改脚本或正式Skill文件。 |
