def isolated_configuration(sdk, *, sandbox):
    # The generated SDK caches the first constructor arguments per Configuration class.
    class IsolatedConfiguration(sdk.Configuration):
        pass

    return IsolatedConfiguration(sandbox=sandbox)

