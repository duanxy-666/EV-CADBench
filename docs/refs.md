# 公开原始技术资料与本版本的使用边界

以下是本次方法设计核对的原始来源，不是本项目从这些仓库复制或下载的真实汽车CAD。数据的版权/工程适用性须分别审查。

1. **CADTestBench**（可执行CAD设计要求测试和变异验证）
   - https://github.com/dimitrismallis/CADTestBench
   - 项目/数据说明：https://huggingface.co/datasets/dimitrismallis/CADTestBench
   - 核心可验证思路：每道题有可执行几何测试，不把建模步骤顺序当唯一答案。
2. **CADGenBench**（私有reference STEP、有效性门槛、几何/接口/拓扑评分）
   - https://github.com/huggingface/cadgenbench
   - 评分原文：https://github.com/huggingface/cadgenbench/blob/main/docs/metrics.md
   - 该项目的具体权重是其自己的比赛协议；**EV-CADBench v2采用自有六维原子测试，不声称复制该权重。**
3. **Autodesk Fusion 360 Gallery Reconstruction**（建模操作JSON与B-Rep原始CAD配套）
   - https://github.com/AutodeskAILab/Fusion360GalleryDataset/blob/master/docs/reconstruction.md
   - 数据说明：https://github.com/AutodeskAILab/Fusion360GalleryDataset
   - 只是CAD建模数据来源的范例，不等于汽车零部件被工程认证。
4. **Open CASCADE (OCCT)**（B-Rep实体有效性与布尔操作）
   - https://www.occt3d.com/dev/doc/refman/html/class_b_rep_check___analyzer.html
   - https://dev.opencascade.org/doc/overview/html/specification__boolean_operations.html
5. **CadQuery**（OCCT Python接口）
   - https://cadquery.readthedocs.io/en/latest/
6. **ezdxf**
   - https://ezdxf.readthedocs.io/en/stable/

**本包中42件源CAD全部由脚本生成，无上述项目专有CAD资产；任何外部真实CAD都需先审核授权与工程正确性。**
