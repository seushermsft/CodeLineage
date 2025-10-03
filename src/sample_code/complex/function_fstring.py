import sql_library

def testing():
    return "hi"

# Sample Python file for SQL query chain analysis
def main():
    root_str = "tesr"
    user_id = f"this is {root_str} - {testing()}"

    sql4 = sql_library.build_query(user_id)
    do_sql(sql4)

if __name__ == "__main__":
    main()

