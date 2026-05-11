  主要修改内容：                                                                                                       
                                                                                                                       
  1. 规则优先级调整 (_load_rules):                                                                                     
    - open_world_detect 优先级提升到 9（高于 detect_closed_set 的 3）                                                  
    - 新增 locate_feature_precise 规则（优先级 8）处理"一角"、"边缘"等精确定位场景
    - locate_feature 规则（优先级 7）处理尾迹等长尾特征
  2. 联动任务检测优化 (_detect_joint_task):
    - 从完整工具注册表获取工具，不再依赖 available_tools 参数
    - 新增"检测+机场/跑道"联动检测，直接返回 [detect_closed_set, segment_by_box]
    - 新增"尾迹+高亮"联动检测，直接返回 [locate_feature, segment_by_point]
  3. 关键修复:
    - 测试用例 2 "把船只尾迹找出来并高亮" → 正确返回 [locate_feature, segment_by_point]
    - 测试用例 6 "找出所有的船只尾迹" → 正确返回 [open_world_detect]
    - 测试用例 8 "检测图中的机场和跑道" → 正确返回 [detect_closed_set, segment_by_box]
    - 测试用例 9 "图中哪些船只是运动状态？请高亮显示" → 正确返回 [locate_feature, segment_by_point]
