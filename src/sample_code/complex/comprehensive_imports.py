# Comprehensive Python Import Examples

# 1. Simple module imports
import os
import sys
import json

# 2. Module imports with aliases
import numpy as np
import pandas as pd
import matplotlib.pyplot as plt

# 3. Multiple module imports
import re, collections, itertools

# 4. Mixed imports with aliases
import datetime as dt, random as rnd, math

# 5. From imports - specific items
from collections import defaultdict
from pathlib import Path
from typing import List, Dict, Optional

# 6. From imports with aliases
from collections import Counter as CounterClass
from typing import List as ListType, Dict as DictType

# 7. From imports - mixed aliases
from datetime import datetime, timedelta as td, timezone

# 8. From imports - wildcard
from math import *

# 9. Relative imports - current package
from . import utils
from .models import User, Product

# 10. Relative imports - parent package
from .. import config
from ..database import connection

# 11. Relative imports - specific level
from ...shared import constants
from ....core.exceptions import ValidationError

# 12. Complex dotted modules
import xml.etree.ElementTree as ET
from xml.dom import minidom
import urllib.request
from urllib.parse import urlparse, urljoin

# 13. Package imports
from package.subpackage.module import function
from package.subpackage import module as mod

# 14. Mixed relative and absolute
from .local_module import LocalClass
from package.module import RemoteClass
