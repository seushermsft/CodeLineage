# Query builder utilities
from config import DEFAULT_LIMIT

def build_user_query(user_id):
    """Build a user-specific query with ID parameter"""
    base_template = "SELECT u.*, p.name as profile_name FROM users u LEFT JOIN profiles p ON u.id = p.user_id"
    where_clause = f" WHERE u.id = {user_id}"
    limit_clause = f" LIMIT {DEFAULT_LIMIT}"
    return base_template + where_clause + limit_clause

def build_admin_query():
    """Build admin-specific query"""
    return "SELECT * FROM users WHERE role = 'admin'"

class QueryBuilder:
    """Builder pattern for constructing SQL queries"""
    
    def __init__(self):
        self.select_fields = []
        self.table_name = None
        self.where_conditions = []
        self.order_by = None
        self.limit_count = None
    
    def select(self, fields):
        """Add SELECT fields"""
        if isinstance(fields, str):
            self.select_fields = [fields]
        else:
            self.select_fields = fields
        return self
    
    def from_table(self, table):
        """Set FROM table"""
        self.table_name = table
        return self
    
    def where(self, field, value):
        """Add WHERE condition"""
        condition = f"{field} = '{value}'"
        self.where_conditions.append(condition)
        return self
    
    def order_by_field(self, field):
        """Set ORDER BY"""
        self.order_by = field
        return self
    
    def limit(self, count):
        """Set LIMIT"""
        self.limit_count = count
        return self
    
    def build(self):
        """Build the final SQL query"""
        if not self.select_fields or not self.table_name:
            raise ValueError("SELECT fields and FROM table are required")
        
        # Build SELECT clause
        select_clause = "SELECT " + ", ".join(self.select_fields)
        
        # Build FROM clause
        from_clause = f" FROM {self.table_name}"
        
        # Build WHERE clause
        where_clause = ""
        if self.where_conditions:
            where_clause = " WHERE " + " AND ".join(self.where_conditions)
        
        # Build ORDER BY clause
        order_clause = ""
        if self.order_by:
            order_clause = f" ORDER BY {self.order_by}"
        
        # Build LIMIT clause
        limit_clause = ""
        if self.limit_count:
            limit_clause = f" LIMIT {self.limit_count}"
        
        return select_clause + from_clause + where_clause + order_clause + limit_clause