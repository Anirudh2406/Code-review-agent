def render_greeting(name):
    template = f"Hello, {name}!"  # Safe f-string, but...
    return template

def render_template(template_str, **kwargs):
    return template_str.format(**kwargs)  # Format string injection

def calculate(expression):
    return eval(expression)  # Arbitrary code execution

def dynamic_import(module_name):
    mod = __import__(module_name)  # Arbitrary module import
    return mod

def render_with_exec(template, context):
    exec(f"result = f'{template}'", context)  # Code injection via exec
    return context.get("result")
