import sql_library
from sql_library import build_query

def process_user_data(user_id, table_name):
    """Function that builds complex SQL queries using imported functions"""
    base_query = sql_library.add_select_clause(table_name)
    filtered_query = sql_library.add_where_clause(base_query, f"id = {user_id}")
    return filtered_query

def advanced_query_builder(user_id):
    """Uses both direct imports and qualified imports"""
    # Using direct import
    query1 = build_query(user_id)
    
    # Using qualified import
    query2 = sql_library.add_where_clause(
        sql_library.add_select_clause("orders"), 
        f"user_id = {user_id} AND status = 'active'"
    )
    
    return query1, query2

def main():
    user_id = 123
    
    # Test case 1: Direct function call chain
    simple_query = process_user_data(user_id, "customers")
    do_sql(simple_query)
    
    # Test case 2: Multiple queries
    query_a, query_b = advanced_query_builder(user_id)
    do_sql(query_a)
    do_sql(query_b)
    
    # Test case 3: Inline complex call
    do_sql(sql_library.add_where_clause(
        process_user_data(user_id, "products"),
        "price > 100"
    ))

if __name__ == "__main__":
    main()
