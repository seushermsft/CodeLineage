# Main module that imports processor
from .processor import process_data, greet
from .utils import add_numbers

def main():
    print(greet())
    print(process_data("test"))
    print(add_numbers(5, 10))
