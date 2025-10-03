import sql_library
from sql_library import build_query

def test_custom_function():
    """Test function that uses a custom SQL execution function"""
    query = build_query(456)
    execute_sql(query)  # Custom target function
    
def another_test():
    """Another test using direct SQL"""
    simple_query = "SELECT * FROM products"
    execute_sql(simple_query)  # Another call to custom function

if __name__ == "__main__":
    test_custom_function()
    another_test()
