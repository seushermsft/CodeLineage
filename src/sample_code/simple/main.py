# Main module with various do_sql usage patterns
from db_utils import do_sql
from query_builder import build_user_query, QueryBuilder
from config import TABLE_PREFIX
import helpers

def simple_query():
    """Simple string literal SQL"""
    do_sql("SELECT * FROM users WHERE active = 1")

def variable_query():
    """SQL built from variable assignment"""
    query = "SELECT id, name FROM products"
    do_sql(query)

def fstring_query(user_id):
    """SQL built using f-string with parameter"""
    table_name = "users"
    query = f"SELECT * FROM {table_name} WHERE id = {user_id}"
    do_sql(query)

def concatenated_query(status):
    """SQL built through string concatenation"""
    base_query = "SELECT * FROM orders"
    where_clause = " WHERE status = '" + status + "'"
    full_query = base_query + where_clause
    do_sql(full_query)

def cross_module_query(user_id):
    """SQL built using imported function"""
    query = build_user_query(user_id)
    do_sql(query)

def complex_query_builder():
    """SQL built using class-based builder pattern"""
    builder = QueryBuilder()
    column = "*"
    # Alias chain to test multi-hop ARG-ALIAS provenance
    a1 = column
    a2 = a1
    selectDetails = f"{a2}"
    query = builder.select(selectDetails).from_table("customers").where("active", "1").build()
    do_sql(query)

def config_based_query():
    """SQL using imported configuration"""
    table = TABLE_PREFIX + "analytics"
    query = f"SELECT COUNT(*) FROM {table}"
    do_sql(query)

def chained_function_calls():
    """SQL built through chained function calls"""
    from helpers import get_base_query, add_filters
    
    base = get_base_query("inventory")
    filtered = add_filters(base, ["active=1", "stock>0"])
    unused = "is this found?"
    do_sql(filtered)

if __name__ == "__main__":
    simple_query()
    variable_query()
    fstring_query(123)
    concatenated_query("pending")
    cross_module_query(456)
    complex_query_builder()
    config_based_query()
    chained_function_calls()