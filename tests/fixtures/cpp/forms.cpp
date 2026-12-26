class Klass : public Base {
 public:
  virtual int pure() const = 0;
  virtual int *pure_pointer() = 0;
  Klass(const Klass&) = delete;
  int& reference() { return n; }
  static auto trailing() -> int { return 1; }
  template <class T>
  void member(T) {}
  friend bool befriended(Klass) { return true; }
};
template <typename T>
void ns::Bar<T>::out_of_line(int n) const {
}
int Bar::qualified() { return 0; }
using Alias = Klass;
template <class T>
concept Small = sizeof(T) < 4;
enum class Color { red };
template <>
struct Spec<int> {};
template <typename T>
T generic(T v) { return v; }
class EXPORT Visible {
  int n;
};
class EXPORT Derived : public Base {
  int n;
};
API_TYPE *
broken_up(void) { return 0; }
