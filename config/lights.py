class LightsInterface:

    def get_state(self):
        raise NotImplementedError

    def turn_on(self):
        raise NotImplementedError

    def turn_off(self):
        raise NotImplementedError

    def set_brightness(self, value):
        raise NotImplementedError

    def set_color(self, rgb):
        raise NotImplementedError

    def activate_scene(self, scene):
        raise NotImplementedError

        