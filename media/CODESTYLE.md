# Codestyle

Here are some rules I usually adhere to while writing the code.

[#1] Do not use Final anywhere unless it's really required

[#2] Do not use private identifier ("_") in variable and object parameter names unless it's really required (we're not writing packages for pypi, so it isn't)

[#3] Implementations of interfaces are named as follows: "implementation keyword" + "interface name" (remove words Abstract and Base if any)
- - UserRepo -> **Alchemy**UserRepo
- - PasswordHasher -> **Argon2**PasswordHasher

[#4] If storage accessor returns value OR **raises an exception**, it's name stars with "get_"

[#5] If storage accessor returns value OR **returns None**, it's name stars with "find_"

[#6] Do not add comments and docstrings if they add no information value for the reader

[#7] Try rewriting the code (e.g. change namings) instead of adding comment or docstring

[#8] Use pathlib instead of `open(*)` or `os.*` (enforced by linter)

[#9] Indent "if", "for" and other code blocks with newlines (except the line nearby refers to the same thing)

[#10] Group code by 2-5 lines, splitting with newlines

[#11] Imports, then constants, then objects, then classes/functions

[#12] Constants at module level are UPPER_SNAKE_CASE, variables are snake_case

[#13] Add "Error" suffix (and not Exception, obviously) for custom exceptions

[#14] Do not set slots=True or frozen=True if there are no noticeable performance boost

[#16] Move to constants every static value (enforced by linter)

[#17] Use `if x := func()` syntax instead of `x = func()` + `if x`; this is the only exception for x is not None

[#18] Do not use `if x := func()` syntax if it leads to long code lines or decreases readability (approx. >60 chars)

[#19] Use `if x is not None` or `if x is None` instead of `if x`

[#20] Clarity is better than short variably names

[#21] Specify `..._INTERVAL` variables always as seconds. Allowed types are `int` or `tuple[int, int]` for range

[#22] Split function if it becomes too big, even if it is used once

[#23] Try to merge if clauses with same condition when possible

[#24] Use `collections` standard library when possible

[#25] Interfaces are protocols

[#26] Do not use word "Interface" in interface names

[#27] If using words "Abstract" or "Base", choose one and use it across all database

[#28] Inherit implementation from interfaces (even if it is protocol) to guarantee implementation

[#29] Consistensy is the key. Make the code look the same everywhere

[#30] Typing is good until it is simple enough to understand. Generics are ok, things like co-/contravariants without justification/explanation are not

[#31] Even though 79 or 80 chars line length is recommended by PEP, use 88 chars - it's more pragmatic. 80 chars usually leads to more lines without actual readability improvement

[#32] Do not add type hints where types can be inferred
- - `a: uuid.UUID = uuid.uuid4()` -> `a = uuid.uuid4()`

[#33] If package has similar classes/functions divided into files, export them and and list them in `__all__` for simplier importing
- - `from backend.iam.ports.user import UserRepo` -> `from backend.iam.ports import UserRepo`
- - Note that it is not required when file groups some entities and merging them will decrease readability (e.g. domain) TODO rewrite it

[#34] Prioritize importing the class/function itself over importing the package. That is **always** the case for typing library
- - `from backend.iam import ports` -> `from backend.iam.ports import UserRepo, OtherRepo`
- - `import typing` -> `from typing import TypeVar`

[#35] There should be single source of truth

[#36] Always use absolute imports

[#37] Arguments must be as broad as possible, return parameters must be as precise as possible

[#38] In generic function/classes, use T as generic parameter name if its purpose is clear and it's the only generic parameter

[#39] Always uuidv7 instead of uuidv4. It's monotonic by time and still has enough random bits

[#40] Keep it simple enough

[#41] If function signature takes more than 1 line, add comma to last argument, so each argument would have its own line

[#42] Add explicit return codes for POST and DELETE methods

[#43] Emit empty line after raise, return, continue, break

[#44] Do not use default values for structs and models. The only exceptions are created_at and updated_at

[#45] If there's two or more asserts, split them from other code by newlines

[#46] The module can import only from the same module, from shared module and from .public files from other modules.
Importing objects from other modules that are not public is prohibited.

[#47] The module should not define anything in its own public.py. Everything should be imported from other files and listed in `__all__`

[#48] The module should not import anything from its own public.py

[#49] Always use Struct (from msgspec) instead of dataclass for sake of consistensy

[#50] Use `__post_init__` only for data validation, never change it

[#51] DI dependencies always go before parameters (they can be optional)

[#52] DI dependencies go in their topsort: services first, then repositories

[#53] DI dependencies order must match the order in provider

[#54] In provider, default scope is always APP. If the scope is REQUEST, it must be passed explicitly
