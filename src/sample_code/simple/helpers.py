# Helper functions for query construction
from config import TABLE_PREFIX

def get_base_query(table_name):
    """Get a base query template for a table"""
    full_table_name = TABLE_PREFIX + table_name
    return f"SELECT * FROM {full_table_name}"

def add_filters(base_query, filters):
    """Add WHERE filters to a base query"""
    if not filters:
        return base_query
    
    filter_conditions = []
    for f in filters:
        # Simple filter parsing - in real code this would be more robust
        filter_conditions.append(f)
    
    where_clause = " WHERE " + " AND ".join(filter_conditions)
    return base_query + where_clause

def get_user_specific_query(user_id, include_deleted=False):
    """Build user-specific query with optional deleted records"""
    base = get_base_query("users")
    filters = [f"id = {user_id}"]
    
    if not include_deleted:
        filters.append("deleted_at IS NULL")
    
    return add_filters(base, filters)

def build_reporting_query(start_date, end_date, metric):
    """Build complex reporting query"""
    table = get_table_for_metric(metric)
    date_filter = f"created_at BETWEEN '{start_date}' AND '{end_date}'"
    
    base = f"SELECT COUNT(*) as {metric}_count FROM {table}"
    return add_filters(base, [date_filter])

def get_table_for_metric(metric):
    """Map metric names to table names"""
    metric_tables = {
        "users": TABLE_PREFIX + "users",
        "orders": TABLE_PREFIX + "orders", 
        "products": TABLE_PREFIX + "products"
    }
    return metric_tables.get(metric, TABLE_PREFIX + "default")