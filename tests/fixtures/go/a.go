package p

func Plain() {}
type Frame struct{}
func (f Frame) Method() {}
type Reader interface {
	Read() error
}
type Alias = int
