"""
Test file for builder pattern analysis with method chaining.
This file demonstrates method chaining patterns commonly used in SQL query builders.
"""

class QueryBuilder:
    def __init__(self):
        self.select_clause = ""
        self.where_clause = ""
        self.query = ""
    
    def AddSelect(self, table):
        self.select_clause = f"SELECT * FROM {table}"
        return self
    
    def AddWhere(self, condition):
        self.where_clause = f"WHERE {condition}"
        return self
    
    def finalize(self):
        self.query = f"{self.select_clause} {self.where_clause}"
        return self.query

def create_builder():
    """Factory function to create a new QueryBuilder instance"""
    return QueryBuilder()

def do_sql(query):
    """Placeholder function for SQL execution"""
    print(f"Executing SQL: {query}")

def test_builder_pattern():
    """Test function demonstrating builder pattern usage"""
    # This should trigger method chain analysis
    result = create_builder().AddSelect("users").AddWhere("id = 123").finalize()
    do_sql(result)

def test_complex_builder():
    """More complex builder pattern test"""
    builder = create_builder()
    builder.AddSelect("products").AddWhere("price > 100")
    final_query = builder.finalize()
    do_sql(final_query)

if __name__ == "__main__":
    test_builder_pattern()
    test_complex_builder()
