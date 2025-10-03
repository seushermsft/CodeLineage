import sql_library
# Sample Python file for SQL query chain analysis
def main():
    user_id = 42
    # Direct assignment
    sql1 = sql_library.add_where_clause(sql_library.add_select_clause("users"), "id = 1")
    do_sql(sql1)
    # String concatenation
    sql2 = sql_library.add_where_clause(sql_library.add_select_clause("users"), f"id = {user_id}")
    do_sql(sql2)
    # String interpolation
    sql3 = f"SELECT * FROM users WHERE id = {user_id}"
    do_sql(sql3)
    # Function call
    sql4 = sql_library.build_query(user_id)
    do_sql(sql4)
    # Inline function call
    do_sql(sql_library.build_query(user_id))
    # Direct string
    do_sql("SELECT * FROM users WHERE id = 99")

    do_sql(sql_library.add_where_clause(sql_library.add_select_clause("table1"), "age > 30"))

if __name__ == "__main__":
    main()

