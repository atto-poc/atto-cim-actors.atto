from reference.cim import Broker


def main():
    broker = Broker()
    a = broker.allocate("layer_a", ((1, 2), (-1, 1)))
    b = broker.allocate("layer_b", ((2, 3),))
    old = broker.submit("layer_a", a, (3, 4))
    a = broker.upgrade("layer_a", a, ((2, 2), (-1, 1)))
    new = broker.submit("layer_a", a, (3, 4))
    old_result = broker.finish("layer_a", old)
    new_result = broker.finish("layer_a", new)
    final = broker.finish("layer_b", broker.submit("layer_b", b, new_result))
    if (old_result, new_result, final) != ((11, 1), (14, 1), (31,)):
        raise RuntimeError("golden inference mismatch")
    broker.release("layer_a", a)
    broker.release("layer_b", b)
    print("CIM_REFERENCE_OK", old_result, new_result, final)


if __name__ == "__main__":
    main()
