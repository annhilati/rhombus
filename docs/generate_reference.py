import re
import subprocess
import griffe
from griffe import Docstring, Module, Class, Function, TypeAlias, Attribute
from pathlib import Path


def dedent(s: str) -> str:
    lines = s.split("\n")
    indentation_to_remove = 0
    for line in lines:
        if line.strip():
            indentation_to_remove = len(line) - len(line.lstrip())
            break
    dedented_lines = []
    for line in lines:
        if not line.strip():
            dedented_lines.append("")
        elif (
            len(line) >= indentation_to_remove
            and line[:indentation_to_remove].isspace()
        ):
            dedented_lines.append(line[indentation_to_remove:])
        else:
            dedented_lines.append(line)
    return "\n".join(dedented_lines).strip()


def escape_markdown(text: str) -> str:
    return re.sub(r"([\\`*_{}\[\]()#+\-.!])", r"\\\1", text)

def format_python_code(code: str) -> str:
    if max((len(line) for line in code.split("\n")), default=0) <= 88:
        return code
    try:
        result = subprocess.run(
            ["ruff", "format", "-"],
            input=code,
            text=True,
            capture_output=True,
            check=True
        )
        return result.stdout.strip()
    except Exception:
        return code

def safe_is_type(obj, attr: str) -> bool:
    try:
        return getattr(obj, attr, False)
    except Exception:
        return False

def is_documented_member(m) -> bool:
    if safe_is_type(m, "is_attribute") and m.name.startswith("__"):
        return False
    if m.name.startswith("_") and not m.name.startswith("__"):
        return False
    if getattr(m, "is_alias", False):
        return getattr(m, "is_exported", False)
    return True


def format_type_parameters(obj) -> str:
    type_params = getattr(obj, "type_parameters", None)
    if not type_params:
        return ""
    parts = []
    for tp in type_params:
        s = tp.name
        if getattr(tp, "bound", None):
            s += f": {tp.bound}"
        if getattr(tp, "default", None):
            s += f" = {tp.default}"
        parts.append(s)
    return f"[{', '.join(parts)}]"


SECTION_NAMES = (
    r"args|arguments|params|parameters|keyword args|keyword arguments|"
    r"other args|other arguments|other params|other parameters|"
    r"type args|type arguments|type params|type parameters|"
    r"raises|exceptions|returns|yields|receives|examples|attributes|"
    r"functions|methods|classes|type aliases|modules|warns|warnings"
)
SECTION_HEADER_RE = re.compile(
    rf"(?m)^(?P<prev>.+\S)[ \t]*\n(?P<header>[ \t]*(?:{SECTION_NAMES}):[ \t]*)$",
    re.IGNORECASE,
)


def render_docstring(docstring: Docstring) -> str:
    if not docstring:
        return ""

    if docstring.value:
        fixed_value = SECTION_HEADER_RE.sub(r"\g<prev>\n\n\g<header>", docstring.value)
        if fixed_value != docstring.value:
            docstring.value = fixed_value
            if "parsed" in docstring.__dict__:
                del docstring.parsed

    parsed = docstring.parsed or None
    if not parsed:
        return docstring.value

    parts: list[str] = []
    for section in parsed:
        try:
            kind = section.kind.value
            if kind == "text":
                # IMPORTANT: Here we can post process
                out = re.sub(r"-{3,}", "", section.value)

                def admonition_repl(match: re.Match):
                    keyword = match.group("keyword").lower()
                    valid_keywords = {
                        "note",
                        "abstract",
                        "info",
                        "tip",
                        "success",
                        "question",
                        "warning",
                        "failure",
                        "danger",
                        "bug",
                        "example",
                        "quote",
                        "attention",
                    }
                    if keyword not in valid_keywords:
                        return match.group(0)
                    if keyword == "attention":
                        keyword = "warning"
                    content = match.group("content").strip()
                    indented = "\n    ".join(content.split("\n"))
                    return f"\n\n!!! {keyword}\n    {indented}\n\n"

                out = re.sub(
                    r"^[ \t]*\*\*(?P<keyword>[A-Za-z]+):\*\*(?P<content>.*?)(?=^[ \t]*\*\*[A-Za-z]+:\*\*|^#{1,6}\s|^-{3,}|^\[.*?\]\(.*?\)|\Z)",
                    admonition_repl,
                    out,
                    flags=re.DOTALL | re.MULTILINE,
                )

                # Fix markdown lists needing a blank line before them
                lines = out.split("\n")
                fixed_lines = []
                for i, line in enumerate(lines):
                    is_list_item = re.match(r"^\s*[-*+]\s", line) or re.match(
                        r"^\s*\d+\.\s", line
                    )
                    if is_list_item and i > 0:
                        prev_line = lines[i - 1]
                        prev_is_list = re.match(r"^\s*[-*+]\s", prev_line) or re.match(
                            r"^\s*\d+\.\s", prev_line
                        )
                        if prev_line.strip() != "" and not prev_is_list:
                            fixed_lines.append("")
                    fixed_lines.append(line)
                out = "\n".join(fixed_lines)
                out = re.sub(r"\n{3,}", "\n\n", out)

                parts.append(out)

            elif kind in ("parameters", "other parameters"):
                title = "Other Parameters" if kind == "other parameters" else "Parameters"
                parts.append(f"**{title}:**\n")
                for param in section.value:
                    if getattr(param, "annotation", None):
                        ann = str(param.annotation)
                        type_str = f" ({ann})" if "`" in ann else f" (`{ann}`)"
                    else:
                        type_str = ""
                    parts.append(f"- `{param.name}`{type_str}: {param.description}")
            elif kind == "returns":
                parts.append("**Returns:**\n")
                for ret in section.value:
                    if getattr(ret, "annotation", None):
                        ann = str(ret.annotation)
                        type_str = f"{ann}: " if "`" in ann else f"`{ann}`: "
                    else:
                        type_str = ""
                    parts.append(f"- {type_str}{ret.description}")
            elif kind == "raises":
                parts.append("**Raises:**\n")
                for exc in section.value:
                    if getattr(exc, "annotation", None):
                        ann = str(exc.annotation)
                        type_str = f"{ann}: " if "`" in ann else f"`{ann}`: "
                    else:
                        type_str = ""
                    parts.append(f"- {type_str}{exc.description}")
            else:
                parts.append(f"**{kind.capitalize()}:**\n")
                if isinstance(section.value, str):
                    parts.append(section.value)
                else:
                    parts.append(str(section.value))
        except Exception:
            parts.append(str(getattr(section, "value", "")))

        parts.append("\n")

    return "\n".join(parts).strip()


def render_function(func: Function) -> str:

    def format_function_signature(func: Function) -> str:
        params = []
        for p in getattr(func, "parameters", []):
            kind_str = str(
                getattr(
                    getattr(p, "kind", None),
                    "name",
                    getattr(getattr(p, "kind", None), "value", ""),
                )
            )
            prefix = ""
            if "var_positional" in kind_str:
                prefix = "*"
            elif "var_keyword" in kind_str:
                prefix = "**"

            s = prefix + p.name
            if p.annotation:
                s += f": {p.annotation}"
            if p.default and not prefix:
                s += f" = {p.default}"
            params.append(s)

        returns = f" -> {func.returns}" if getattr(func, "returns", None) else ""

        decorators_list = []
        for dec in getattr(func, "decorators", []):
            val = getattr(dec, "value", dec)
            decorators_list.append(f"@{val}\n")

        # Fallback for labels if decorators list is empty or doesn't include them
        labels = getattr(func, "labels", set())
        if "classmethod" in labels and not any(
            "classmethod" in d for d in decorators_list
        ):
            decorators_list.insert(0, "@classmethod\n")
        elif "staticmethod" in labels and not any(
            "staticmethod" in d for d in decorators_list
        ):
            decorators_list.insert(0, "@staticmethod\n")

        decorators = "".join(decorators_list)

        type_params = format_type_parameters(func)

        return f"{decorators}def {func.name}{type_params}({', '.join(params)}){returns}: ..."

    signatures = []
    if hasattr(func, "overloads") and func.overloads:
        for overload in func.overloads:
            signatures.append(format_function_signature(overload))
    else:
        signatures.append(format_function_signature(func))

    sig_block = format_python_code("\n".join(signatures))

    return f"""
### {escape_markdown(func.name)}

```python
{sig_block}
```

{render_docstring(func.docstring)}
    """


def render_property(attr: Attribute) -> str:
    annotation = f" -> {attr.annotation}" if attr.annotation else ""
    return f"""
### {escape_markdown(attr.name)}

```python
@property
def {attr.name}(self){annotation}: ...
```

{render_docstring(attr.docstring)}
    """


def render_constant(attr: Attribute) -> str:
    parts = []
    if attr.annotation:
        parts.append(f"{attr.name}: {attr.annotation}")
    else:
        parts.append(attr.name)
        
    if attr.value:
        parts[-1] += f" = {attr.value}"

    sig = format_python_code("\n".join(parts))
    
    return f"""
### {escape_markdown(attr.name)}

```python
{sig}
```

{render_docstring(attr.docstring)}
    """


def render_typealias(obj: TypeAlias) -> str:
    return f"""
### {escape_markdown(obj.name)}

```python
type {obj.name} = {obj.value}
```

{render_docstring(obj.docstring)}
    """


def render_class_members(obj: Class) -> str:
    constructors: list[Function] = []
    constants: list[Attribute] = []
    properties: list[Attribute] = []
    methods: list[Function] = []
    static_methods: list[Function] = []

    for m in obj.all_members.values():
        if not is_documented_member(m):
            continue

        if safe_is_type(m, "is_function"):
            labels = m.labels or set()

            if m.name in ("__init__", "__new__"):
                constructors.append(m)
            elif (
                "classmethod" in labels
                and getattr(m, "returns", None)
                and (obj.name in str(m.returns) or "Self" in str(m.returns))
            ):
                constructors.append(m)
            elif "staticmethod" in labels or "classmethod" in labels:
                static_methods.append(m)
            else:
                methods.append(m)

        elif safe_is_type(m, "is_attribute"):
            labels = m.labels or set()
            if "property" in labels:
                properties.append(m)
            else:
                is_field = False
                if m.annotation and "instance-attribute" in labels:
                    if not m.name.isupper():
                        is_field = True
                
                if not is_field:
                    constants.append(m)

    constructors.sort(key=lambda m: m.name)
    constants.sort(key=lambda m: m.name)
    properties.sort(key=lambda m: m.name)
    methods.sort(key=lambda m: (m.name.startswith("__"), m.name))
    static_methods.sort(key=lambda m: m.name)

    if not (constructors or constants or properties or methods or static_methods):
        return ""

    return f"""
{"## Constructors" if constructors else ""}

{"\n\n---\n".join([render_function(f) for f in constructors])}

{"\n---\n## Constants" if constants else ""}

{"\n\n---\n".join([render_constant(c) for c in constants])}

{"\n---\n## Properties" if properties else ""}

{"\n\n---\n".join([render_property(p) for p in properties])}

{"\n---\n## Methods" if methods else ""}

{"\n\n---\n".join([render_function(f) for f in methods])}

{"\n---\n## Static & Class Methods" if static_methods else ""}

{"\n\n---\n".join([render_function(f) for f in static_methods])}
    """


def render_module_functions(obj: Module) -> str:
    regular_functions = sorted(
        [
            m
            for m in obj.all_members.values()
            if safe_is_type(m, "is_function") and is_documented_member(m)
        ],
        key=lambda m: m.name,
    )

    if not regular_functions:
        return ""

    return f"""
## Functions

{"\n\n---\n".join([render_function(f) for f in regular_functions])}
    """


def is_dataclass_like(obj: Class) -> bool:
    target = getattr(obj, "final_target", obj)
    classes_to_check = [target]
    try:
        classes_to_check.extend(target.mro())
    except Exception:
        pass
    for cls in classes_to_check:
        if "dataclass" in (getattr(cls, "labels", None) or set()):
            return True
        if any(
            "dataclass" in str(getattr(dec, "value", dec))
            for dec in getattr(cls, "decorators", [])
        ):
            return True
        if getattr(cls, "name", None) == "DatapackNode":
            return True
    return False


def format_class_signature(obj: Class) -> str:
    target = getattr(obj, "final_target", obj)
    parts = []
    for dec in getattr(target, "decorators", []):
        val = getattr(dec, "value", dec)
        parts.append(f"@{val}")

    bases = [str(b) for b in getattr(target, "bases", [])]
    bases = [b for b in bases if b != "object"]
    bases_str = f"({', '.join(bases)})" if bases else ""

    type_params = format_type_parameters(target)

    fields: list[str] = []
    if is_dataclass_like(target):
        for m in target.all_members.values():
            if m.name.startswith("_") or not safe_is_type(m, "is_attribute"):
                continue
            if getattr(m, "is_alias", False) and not getattr(m, "inherited", False) and not getattr(m, "is_exported", False):
                continue
            labels = getattr(m, "labels", None) or set()
            if m.annotation and "instance-attribute" in labels and not m.name.isupper():
                field_line = f"    {m.name}: {m.annotation}"
                if m.value:
                    field_line += f" = {m.value}"
                fields.append(field_line)

    if fields:
        parts.append(f"class {obj.name}{type_params}{bases_str}:")
        parts.extend(fields)
    else:
        parts.append(f"class {obj.name}{type_params}{bases_str}: ...")

    sig = format_python_code("\n".join(parts))
    return f"```python\n{sig}\n```\n"


def render_module_or_class(
    obj: Module | Class,
    parent_path: Path = Path("."),
    repo_url: str = "https://github.com/annhilati/rhombus/blob/main",
) -> dict[Path, str]:
    files: dict[Path, str] = {}

    submodules: list[Module] = sorted(
        [
            m
            for m in obj.all_members.values()
            if safe_is_type(m, "is_module") and is_documented_member(m)
        ],
        key=lambda m: m.name,
    )
    classes: list[Class] = sorted(
        [
            m
            for m in obj.all_members.values()
            if safe_is_type(m, "is_class") and is_documented_member(m)
        ],
        key=lambda m: m.name,
    )
    typealiases: list[TypeAlias] = sorted(
        [
            m
            for m in obj.all_members.values()
            if safe_is_type(m, "is_type_alias") and is_documented_member(m)
        ],
        key=lambda m: m.name,
    )
    constants: list[Attribute] = sorted(
        [
            m
            for m in obj.all_members.values()
            if safe_is_type(m, "is_attribute") and safe_is_type(obj, "is_module") and is_documented_member(m)
        ],
        key=lambda m: m.name,
    )

    functions_block = (
        render_class_members(obj)
        if safe_is_type(obj, "is_class")
        else render_module_functions(obj)
    )
    class_signature = format_class_signature(obj) if safe_is_type(obj, "is_class") else ""
    obj_type_name = "Class" if safe_is_type(obj, "is_class") else "Module"

    rel_path = getattr(obj, "relative_filepath", getattr(obj, "filepath", ""))
    rel_path_str = (
        rel_path.as_posix()
        if hasattr(rel_path, "as_posix")
        else Path(str(rel_path)).as_posix()
    )

    base_repo_url = repo_url.replace("/tree/", "/blob/")

    is_dir = False
    if safe_is_type(obj, "is_module"):
        if rel_path_str.endswith("__init__.py"):
            is_dir = True
            rel_path_str = rel_path_str[:-12]
        elif not rel_path_str.endswith(".py"):
            is_dir = True

    if is_dir:
        source_url = f"{base_repo_url.replace('/blob/', '/tree/')}/{rel_path_str}"
    else:
        line_suffix = ""
        if getattr(obj, "lineno", None) and getattr(obj, "endlineno", None):
            line_suffix = f"#L{obj.lineno}-L{obj.endlineno}"
        source_url = f"{base_repo_url}/{rel_path_str}{line_suffix}"

    root = f"""---
title: {obj.name}
---

<h6>{obj_type_name} <code>{obj.path}</code> • <a href="{source_url}">View Source</a> {'• <a href="..">Go back</a>' if obj.parent else ""}</h6>
{"# " + escape_markdown(obj.name) if not obj.docstring or (not obj.docstring.value.startswith("# ") and "\n# " not in obj.docstring.value) else ""}

{class_signature}
{render_docstring(obj.docstring)}

{"## Modules" if submodules else ""}

{"\n".join([f"- [`{module.name}`]({module.name})" for module in submodules])}

{"## Classes" if classes else ""}

{"\n".join([f"- [`{c.name}`]({c.name})" for c in classes])}

{"## Types" if typealiases else ""}

{"\n\n".join([render_typealias(t) for t in typealiases])}

{"## Constants" if constants else ""}

{"\n\n".join([render_constant(c) for c in constants])}

{functions_block}
"""

    for m in submodules:
        files.update(render_module_or_class(m, parent_path / obj.name))

    for c in classes:
        files.update(render_module_or_class(c, parent_path / obj.name))

    files[(parent_path / obj.name / "index")] = root
    return files


if __name__ == "__main__":
    files = render_module_or_class(griffe.load("rhombus", docstring_parser="google"))

    for path, content in files.items():
        out_path = Path(__file__).parent / "reference" / path.with_suffix(".md")
        out_path.parent.mkdir(parents=True, exist_ok=True)
        with open(out_path, "w", encoding="utf-8") as f:
            f.write(content)
