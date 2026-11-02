#!/usr/bin/env python
    import openpyxl



    wb = openpyxl.load_workbook(INPUT_PATH)
    ws = wb["工作表1"]

    # Count items from column B (ITEM), starting from row 2 (skip header)
    item_counts = {}
    for row_idx in range(2, ws.max_row + 1):
        cell = ws.cell(row=row_idx, column=2)
        item_value = cell.value
        if item_value:
            item_counts[item_value] = item_counts.get(item_value, 0) + 1

    # Custom sort: A006, A004, A005 (priority 0), then alphabetical for rest
    custom_order = {'A006': 0, 'A004': 1, 'A005': 2}

    def sort_key(item):
        if item in custom_order:
            return (0, custom_order[item], item)
        return (1, item)

    sorted_items = sorted(item_counts.keys(), key=sort_key)

    # Max rows needed (I2:J7 = header + 5 data rows)
    max_data_rows = min(len(sorted_items), 5)

    # Clear the range I2:J7
    for row in range(2, 8):
        ws.cell(row=row, column=9, value=None)
        ws.cell(row=row, column=10, value=None)

    # Write headers at I2 and J2 with left alignment
    ws.cell(row=2, column=9, value='ITEM')
    ws.cell(row=2, column=10, value='Qty')

    # Write data rows from I3:J7 for items within range
    for idx in range(max_data_rows):
        row_num = idx + 3
        ws.cell(row=row_num, column=9, value=sorted_items[idx])
        ws.cell(row=row_num, column=10, value=item_counts[sorted_items[idx]])

    wb.save(OUTPUT_PATH)
    