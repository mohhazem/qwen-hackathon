from fastapi import Request


def get_repo(request: Request):
    return request.app.state.repo


def get_runner(request: Request):
    return request.app.state.runner


def get_events(request: Request):
    return request.app.state.events


def get_human_sessions(request: Request):
    return request.app.state.human_sessions
