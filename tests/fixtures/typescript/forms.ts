class Klass {
  handleClick = () => {};
  private static make = function () {};
}
const cast = (() => 1) as Foo;
const checked = (() => 1) satisfies Foo;
declare function declared(a: number): void;
abstract class Base {
  abstract area(): number;
}
namespace Space {}
interface Shape {
  size(): number;
}
const RefCast = forwardRef((p, r) => 1) as Foo;
const MemoCast = React.memo(() => 1) satisfies Foo;
const CbCast = useCallback(() => 1, []) as Foo;
class Typed {
  castField = memo(() => 1) as Foo;
}
