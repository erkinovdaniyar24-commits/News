from aiogram.fsm.state import State, StatesGroup


class Onboarding(StatesGroup):
    name             = State()
    country          = State()
    language         = State()
    role             = State()
    field            = State()
    professional_topics = State()
    interest_topics  = State()
    hobbies          = State()
    block_topics     = State()
    confirm          = State()
