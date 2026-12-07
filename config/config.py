# Read secrets.yml to identify configured services and credentials.
# Discover and load available service connectors.
# Ask each connector to authenticate and discover its available resources.
# Aggregate discovered applications, entities, and capabilities.
# Display available applications and discovered entities on the PC.
# Allow users to select which applications and entities will be deployed.
# Merge application defaults into config.yml, preserving existing user settings.
# Generate the final configuration for the knob.


import yaml

with open("../board/config.yml", "r") as f:
    config = yaml.safe_load(f)
# my_config = config["HALights"]

with open("../board/secret.yml", "r") as f:
    secret = yaml.safe_load(f)

# load the config and secrets.
#iterate over secrets.  

# show available config on left; show actual config on right
# config is room --> entity

# config needs to name a service provider
# service provider needs to implement the 