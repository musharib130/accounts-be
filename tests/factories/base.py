class SQLModelFactory:
    @classmethod
    def build(cls, **overrides):
        raise NotImplementedError

    @classmethod
    def create(cls, _session, **overrides):
        instance = cls.build(**overrides)
        _session.add(instance)
        _session.commit()
        _session.refresh(instance)
        return instance
