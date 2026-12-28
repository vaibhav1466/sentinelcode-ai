"""Extract bounded structural metadata. No source text in results."""
import json
import re
import tomllib
from functools import lru_cache
from pathlib import PurePosixPath

GRAMMARS = {"py": "python", "js": "javascript", "jsx": "javascript",
            "ts": "typescript", "tsx": "tsx", "php": "php"}
MANIFESTS = {"package.json", "composer.json", "pyproject.toml", "requirements.txt"}
FRAMEWORKS = {
    "python": {"django": "Django", "fastapi": "FastAPI", "flask": "Flask"},
    "javascript": {"next": "Next.js", "express": "Express", "@nestjs/core": "NestJS"},
    "php": {"laravel/framework": "Laravel", "symfony/framework-bundle": "Symfony",
            "illuminate": "Laravel components", "symfony": "Symfony components"},
}
MAX_SOURCE = 256 * 1024
MAX_FACTS = 1000
SYMBOLS = {"class_definition": "class", "class_declaration": "class",
           "function_definition": "function", "function_declaration": "function",
           "method_definition": "method", "method_declaration": "method"}


def classify(path):
    file = PurePosixPath(path)
    if file.name in MANIFESTS:
        return file.name, "manifest"
    if file.name == "SECURITY-CONTROLS.md":
        return "controls", "documentation"
    suffix = file.suffix.lower()[1:]
    if suffix in GRAMMARS:
        component = next((p for p in ("tests", "controllers", "services", "models",
                                      "middleware", "views") if p in file.parts[:-1]), "module")
        return GRAMMARS[suffix], component
    if suffix in {"yaml", "yml", "ini", "toml", "json", "cfg"} or file.name in {
            "Dockerfile", ".env", ".gitlab-ci.yml"}:
        return None, "configuration"
    return None, "other"


# Parsers are cached per grammar; the heavy tree-sitter imports stay lazy so
# the core CLI works without the optional [structure] extra installed.
@lru_cache
def parser(kind):
    from tree_sitter import Language, Parser
    import tree_sitter_python
    import tree_sitter_javascript
    import tree_sitter_typescript
    import tree_sitter_php
    factories = {"python": tree_sitter_python.language,
                 "javascript": tree_sitter_javascript.language,
                 "typescript": tree_sitter_typescript.language_typescript,
                 "tsx": tree_sitter_typescript.language_tsx,
                 "php": tree_sitter_php.language_php}
    return Parser(Language(factories[kind]()))


def dependencies(kind, text):
    if kind == "requirements.txt":
        for line in text.splitlines():
            line = line.strip()
            if line and not line.startswith("#"):
                yield package_name(line)
    elif kind == "pyproject.toml":
        items = tomllib.loads(text).get("project", {}).get("dependencies", [])
        if not isinstance(items, list):
            raise ValueError
        for item in items:
            yield package_name(item)
    else:
        data = json.loads(text)
        groups = ("require", "require-dev") if kind == "composer.json" else (
            "dependencies", "devDependencies", "peerDependencies", "optionalDependencies")
        for key in groups:
            yield from data.get(key, {}).keys()


def package_name(item):
    match = re.match(r"([a-zA-Z0-9_.-]+)(?=[\s\[<>=!~;@]|$)", item)
    if not match:
        raise ValueError
    return match[1]


def walk(root):
    cursor = root.walk()
    while True:
        yield cursor.node
        if cursor.goto_first_child():
            continue
        while not cursor.goto_next_sibling():
            if not cursor.goto_parent():
                return


def syntax(kind, data):
    tree = parser(kind).parse(data)
    if tree.root_node.has_error:
        raise ValueError
    if kind == "php":
        if b"<?" not in data:
            raise ValueError
        namespaces = [n for n in tree.root_node.named_children if n.type == "namespace_definition"]
        if len(namespaces) == 1:
            ns = namespaces[0]
            name = ns.child_by_field_name("name")
            if name and not ns.child_by_field_name("body"):
                yield "namespace", name.text.decode(), ns.start_point.row + 1
    for node in walk(tree.root_node):
        field = node.child_by_field_name
        name = field("name")
        tag = SYMBOLS.get(node.type)
        if node.type == "variable_declarator" and field("value") and field("value").type in (
                "arrow_function", "function_expression"):
            tag = "function"
        line = node.start_point.row + 1
        if tag and name:
            yield tag, name.text.decode(), line
        if kind == "python":
            if node.type == "import_from_statement" and field("module_name"):
                yield "imports", field("module_name").text.decode(), line
            elif node.type == "import_statement":
                for item in node.children_by_field_name("name"):
                    target = item.child_by_field_name("name") or item
                    yield "imports", target.text.decode(), line
        elif kind == "php" and node.type == "namespace_use_clause":
            for child in node.named_children:
                if child.type in ("qualified_name", "name", "namespace_name"):
                    yield "imports", child.text.decode(), line
                    break
        elif node.type in ("import_statement", "export_statement") and field("source"):
            yield "imports", field("source").text.decode()[1:-1], line
        elif node.type == "call_expression" and field("function") and (
                field("function").type == "identifier" and field("function").text == b"require"):
            args = field("arguments")
            if args and args.named_child_count == 1 and args.named_child(0).type == "string":
                yield "imports", args.named_child(0).text.decode()[1:-1], line


def extract(kind, data):
    ecosystem = {"pyproject.toml": "python", "requirements.txt": "python",
                 "package.json": "javascript", "composer.json": "php",
                 "tsx": "javascript", "typescript": "javascript"}.get(kind, kind)
    facts = set()
    try:
        text = data.decode("utf-8")
        if "\x00" in text:
            raise ValueError
        if kind in MANIFESTS:
            entries = (("depends", dep, None) for dep in dependencies(kind, text))
        elif kind == "controls":
            entries = (("documents", line[11:], i) for i, line in enumerate(text.splitlines(), 1)
                       if re.fullmatch(r"## Control [A-Z][A-Z0-9_-]{0,63}", line))
        else:
            entries = syntax(kind, data)
        for tag, value, line in entries:
            if not re.fullmatch(r"[\w@./$\\-]{1,160}", value):
                return "unsupported-syntax", []
            facts.add((tag, value, line))
            if tag in ("imports", "depends"):
                key = value.lower()
                if tag == "imports":
                    if ecosystem == "php":
                        key = key.lstrip("\\").split("\\")[0]
                    elif ecosystem == "python":
                        key = key.split(".")[0]
                    elif not key.startswith("@"):
                        key = key.split("/")[0]
                # Normalise import roots per ecosystem so nested module paths
                # (django.db, Laravel\..., @nestjs/common) map to one framework.
                framework = FRAMEWORKS[ecosystem].get(key)
                if framework:
                    facts.add(("framework-signal", framework, None))
            if len(facts) > MAX_FACTS:
                return "fact-limit", []
    except (ValueError, TypeError, AttributeError, RecursionError, OverflowError):
        return "invalid-or-unsupported", []
    return "parsed", sorted(facts)
