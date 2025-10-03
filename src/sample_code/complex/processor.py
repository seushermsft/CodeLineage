# Module that imports utils
from . import utils
import json

def process_data(data):
    result = utils.add_numbers(1, 2)
    return json.dumps({"result": result, "data": data})

def greet():
    return utils.hello_world()
