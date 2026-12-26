class Klass {
  handleClick = () => {};
  static make = function () {};
}
const Memo = React.memo(() => 1);
const cb = useCallback(() => 1, []);
const Ref = memo(forwardRef((p, r) => 1));
const wrapped = (() => 1);
