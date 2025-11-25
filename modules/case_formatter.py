# modules/case_formatter.py

def format_case_description(case_item: dict) -> str:
    """
    将原始案例信息格式化为自然语言判例摘要
    """
    return (
        f"ID #{case_item['id']}：{case_item['defendant']} 向海外市场出口{case_item['product_involved']}，"
        f"因 {case_item['cause']}，被 {case_item['plaintiff']} 提起诉讼或处罚，案件依据《{case_item['instruction']}》裁决，"
        f"最终导致产品下架、赔偿损失或账户冻结等严重后果。"
    )
