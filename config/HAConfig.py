import lights

class HALights(LightsInterface):

    def get_state(self):
        return {
            "state": "on",
            "brightness": 180,
            "rgb": (255, 100, 20),
            "scene": ["Relax", "Reading", "Party"]
        }

class HAConfig:

    def discover(self):
        # Authenticate and discover HA resources
        pass

    def get_capabilities(self):
        # Report supported capabilities
        pass

    def execute(self, action, parameters):
        # Translate and send HA API request
        pass

        