# EV-CADBench v3 · 图片与技术资料来源声明

**使用范围：个人学习、课程项目检查、非公开研究与个人简历项目证明。**  
**资料状态：截至 2026-12-10；本声明按已登记的来源填写，不把来源线索写成已取得的图片或 CAD。**

## 1. 项目资料使用说明

EV-CADBench v3 面向量产智能电动汽车底盘，题库按八个单元组织，包含 48 个零部件研究对象及四种 CAD JSON 任务形式，形成 192 份题目文件。题目分类、工程约束设计、JSON 编译与评分代码属于本项目的研究与实现工作；所引用的厂家技术信息、摄影作品、商标以及可能使用的第三方 CAD 文件，其权利仍属于相应权利人。

本项目拟将公开资料中的实拍照片作为非公开研究和答辩参考。对每张使用的图片记录**原始网页、作者或发布者、目标零件/车型、使用方式、许可信息、获取日期、是否裁剪以及是否与 CAD 真值配对**。图片可作为识别零件外形和构造考试题的辅助资料；不能仅凭一张公开照片宣称已经获得对应零件的准确尺寸、内部结构或原厂 CAD。

本声明不是版权转让或转载授权文件。不因项目非商业、仅用于课程或附上链接，就一概视为获得了图片的所有使用权限。内部学习研究、课堂展示、将完整资料包发给第三方、在互联网公开展示，是需要分别判断的场景。

## 2. 已登记的实物摄影来源

以下为当前项目的**图片来源线索**，不是已下载的实物图片数量；`catalog/photo_sources.json` 保存机器可读对应关系。

| 编号 | 拍摄对象 / 来源 | 对应题目对象 | 作者 / 发布者 | 当前许可与资料状态 |
|---|---|---|---|---|
| `PIC-BYD-SEAL-SUSP-01` | [BYD Seal 前轮悬架在车状态的真实实拍，含下控制臂及其连接位置](https://www.team-bhp.com/forum/electric-cars/279583-byd-seal-review.html) | U02-02 | Team-BHP forum / photographer to be confirmed | All rights reserved / no reuse license verified；本地研究来源链接，未核实可对外转载 |
| `PIC-TESLA-M3-KNUCKLE-01` | [2024+ Tesla Model 3 Highland front-left steering knuckle, listing says part 1344311-00-E](https://www.ebay.com/itm/236528163419) | U05-01 | Original listing photographer / seller | Seller photograph; no reuse license verified；本地研究来源链接，未核实可对外转载 |
| `PIC-TESLA-M3-TOE-01` | [2024+ Tesla Model 3 rear lower toe link assembly, real removed component photographs](https://www.ebay.com/itm/317574632514) | U02-06 | Original listing photographer / seller | Seller photograph; no reuse license verified；本地研究来源链接，未核实可对外转载 |
| `PIC-VW-ID4-SUBFRAME-01` | [2021–2023 Volkswagen ID.4 rear subframe, removed component product photographs](https://www.ebay.com/itm/296307207115) | U01-04 | Original listing photographer / seller | Seller photograph; no reuse license verified；本地研究来源链接，未核实可对外转载 |
| `PIC-XIAOMI-YU7-BRAKE-01` | [小米 YU7 量产底盘实拍解读页面，包含 Brembo 前四活塞卡钳介绍；具体图片待逐张核对](https://chejiahao.autohome.com.cn/info/21218381) | U04-02 | Original site publisher/photographer | Article/photographs; no reuse license verified；本地研究来源链接，未核实可对外转载 |
| `PIC-VW-ID3-REAR-CC-01` | [真实大众 ID.3 后部悬架及电动底盘实拍；当前 48 件题库不包含该确切车型/部件](https://commons.wikimedia.org/wiki/File:Volkswagen_ID.3_rear_wheels_suspension_electric_car_chassis_DSC_0058_(52147950291).jpg) | 无；其他车型背景资料 | Bill Abbott | [CC BY-SA 2.0](https://creativecommons.org/licenses/by-sa/2.0/)；已核对开放许可证 |
| `PIC-VW-ID3-FRONT-CC-02` | [真实大众 ID.3 悬架与车身底盘实拍，页面含摄影者和授权条件；不是 ID.4](https://commons.wikimedia.org/wiki/File:Volkswagen_ID.3_rear_wheels_suspension_electric_chassis_%26_body_DSC_0059_(1)_(52147950716).jpg) | 无；其他车型背景资料 | Bill Abbott | [CC BY-SA 2.0](https://creativecommons.org/licenses/by-sa/2.0/)；已核对开放许可证 |

**记录规则：** 图片作者或权利人不明确时，标记“待核实”，不能把电商卖家自动视作摄影者。开放许可图片在使用或裁剪时，应按其许可记录署名、源链接、许可链接和修改情况。来源网页展示了实物，不等于其图片已经与项目的 CAD 金标属于同一零件版本。

## 3. 量产车型及零部件技术资料来源

下列厂家来源主要用于确认**量产车型及底盘部件/系统存在性**、名称和工程背景，不能代替制造图、精确公差或 STEP 真值。具体题目到资料的映射以 `catalog/parts.json` 中的 `source_id` 为准。

| 来源编号 | 厂商 | 官方资料 |
|---|---|---|
| `TESLA_M3_24` | Tesla | [Model 3 (2024+) Service Manual](https://service.tesla.com/docs/Model3/ServiceManual/2024/en-us/) |
| `TESLA_M3_17` | Tesla | [Model 3 (2017–2023) Service Manual](https://service.tesla.com/docs/Model3/ServiceManual/en-us/) |
| `TESLA_CYBER` | Tesla | [Cybertruck Service Manual](https://service.tesla.com/docs/Cybertruck/ServiceManual/en-us/) |
| `NIO_ET5_REACH` | NIO | [ET5 REACH Article 33, v1.1](https://cdn-udp-public.eu.nio.com/www-nio/cdn-static/luban/nextjs/images/bf990d389d9a18fe9f93fc8c86ccc3ac8284cd6b114938b46447cd3f37213561/esg/regulations/ET5_Communication_REACH_Art.33.pdf) |
| `NIO_ET5` | NIO | [ET5 Model Information](https://www.nio.com/et5) |
| `NIO_ET5_EU` | NIO | [ET5 European Model Information](https://www-global-eu.nio.com/et5) |
| `BYD_SEAL` | BYD | [SEAL Technical Overview](https://media.byd.com/byd-seal-arrives-in-europe-setting-the-standard-in-breakthrough-technology-and-stunning-design/?lang=eng) |
| `BYD_SEAL_EU` | BYD | [SEAL 8-in-1 Drive & CTB](https://www.byd.com/eu/electric-cars/seal) |
| `XPENG_P7PLUS` | XPENG | [P7+ Launch](https://www.xpeng.com/news/01930746569a92fa54be8a0282aa0031) |
| `XPENG_G6` | XPENG | [G6 Specifications](https://www.xpeng.com/ae/g6specs.html) |
| `XPENG_G6_BODY` | XPENG | [G6 Body Platform](https://www.xpeng.com/ae/g6.html) |
| `XIAOMI_YU7` | Xiaomi | [Xiaomi YU7 Launch Details](https://www.mi.com/sg/discover/article?id=4951) |
| `VW_ID4_CHASSIS` | Volkswagen | [ID.4 Chassis](https://www.volkswagen-newsroom.com/en/press-releases/well-balanced-and-sporty-at-the-same-time-the-new-id4-chassis-6618) |
| `VW_ID4_DRUM` | Volkswagen | [ID.4 Pro 4MOTION Chassis](https://www.volkswagen-newsroom.com/en/volkswagen-id4-pro-4motion-15130/chassis-15132) |
| `VW_ID4_BATTERY` | Volkswagen | [ID.4 Battery and Charging Options](https://www.volkswagen-newsroom.com/en/the-id4-from-volkswagen-15712/battery-and-charging-options-15721) |
| `HYUNDAI_EGMP` | Hyundai | [E-GMP Platform (Production Applications)](https://www.hyundai.com/worldwide/en/newsroom/detail/0000000812) |
| `HYUNDAI_IONIQ5` | Hyundai | [IONIQ 5 Technical Specifications](https://www.hyundai.com/content/dam/hyundai/au/en/models/ioniq5/images/IONIQ5_SpecTable_Sept_2021.pdf) |
| `MERCEDES_EQS` | Mercedes-Benz | [Rear-axle Steering Production Engineering](https://group.mercedes-benz.com/technology/innovation/development/accident-free-driving.html) |

## 4. 参考数据集的来源规范

本项目记录方式参考下列公开数据集/数据卡规范：

- **COCO**：区分标注权利和原始图片权利，图片需遵守其原始来源的使用条款：https://cocodataset.org/dataset/termsofuse.htm
- **Open Images**：说明图像所列许可证并提醒逐图核实权利状况：https://github.com/openimages/dataset/blob/main/READMEV1.md
- **Hugging Face Dataset Cards**：通过数据卡说明数据来源、使用范围和许可：https://huggingface.co/docs/hub/datasets-cards

## 5. 个人/课程研究使用与后续公开的边界

《中华人民共和国著作权法》（2020 年修正）第二十四条涉及个人学习、研究或欣赏等特定合理使用场景，适用时仍有署名及不得不合理损害权利人合法权益等要求。对在中国境外获得、使用或展示的素材，也需关注实际适用的法律和网站条款。官方原文：https://www.ncac.gov.cn/xxfb/flfg/flfg_532/202103/t20210309_50530.html

当前内部课程交付可将这份声明与项目工程一同提交，并在作品页/答辩说明中明确“第三方实拍图片仅用于非公开研究参考，不代表汽车厂商参与或认可本项目”。若日后准备公开 GitHub、发论文、将实拍照片放入公开演示视频或公开简历附件，需先逐图确认该种使用的权限；无法确认时，使用授权图片或仅保留公开页面引用。

## 6. 交付状态与后续登记要求

- 题目文件：**192 份**；图片来源登记：**7 条**；厂家技术来源：**18 条**。
- 当前资料包中**没有收录上述图片原文件**，`input.photos` 尚未填入本地可读取图片；已有网页链接不等于图片已正式采集。
- 尚未完成的工作：核实每张照片与目标车型零件的对应关系、记录本地文件名及 SHA-256、建立同物同版本 CAD 或测量金标、审查各题评分合同。
- F 类任务中的部分尺度为本项目**自定义考试参数**，不可写成原厂制造尺寸。
- 如新增或替换图片，先更新 `catalog/photo_sources.json`，再更新本声明；一张照片被多个题目引用时只需登记一次来源，并列出全部关联题号。

---

*本声明针对当前非公开项目的来源管理，不构成法律意见或对第三方素材权利的保证。*
