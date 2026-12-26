interface Props {
  n: number;
}
type Alias = Props;
export function Widget(p: Props) {
  return <div>{p.n}</div>;
}
abstract class Base {}
const Arrow = () => <br />;
