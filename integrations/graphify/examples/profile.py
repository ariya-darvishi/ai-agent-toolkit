def profile_state(user):
    return user["name"]


def show_profile(user):
    return profile_state(user).upper()
