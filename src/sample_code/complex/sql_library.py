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
