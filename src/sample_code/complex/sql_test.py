# Sample Python file for SQL query chain analysis
def get_table():
    return "users"

def add_select_clause(table_name):
    clause = f"SELECT * FROM {table_name}"
    return clause

def add_where_clause(select_clause, filter):
    clause = f"{select_clause} WHERE {filter}"
    return clause

def build_query(user_id):
    base = "SELECT * FROM " + get_table()
    where = f" WHERE id = {user_id}"
    sql = base + where
    return sql

def main():
    user_id = 41
    # Direct assignment
    sql1 = "SELECT * FROM users WHERE id = 1"
    do_sql(sql1)
    # String concatenation
    sql2 = "SELECT * FROM users WHERE id = " + str(user_id)
    do_sql(sql2)
    # String interpolation
    sql3 = f"SELECT * FROM users WHERE id = {user_id}"
    do_sql(sql3)
    # Function call
    sql4 = build_query(user_id)
    do_sql(sql4)
    # Inline function call
    do_sql(build_query(user_id))
    # Direct string
    do_sql("SELECT * FROM users WHERE id = 99")

    do_sql(add_where_clause(add_select_clause("table1"), "age > 30"))

if __name__ == "__main__":
    main()

