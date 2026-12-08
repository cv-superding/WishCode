// {{PROJECT_SLUG}} 入口。由 WishCode 生成的 Go 骨架。
package main

import (
	"fmt"
	"os"

	"{{MODULE_PATH}}/internal/greeting"
)

func main() {
	name := "WishCode"
	if len(os.Args) > 1 {
		name = os.Args[1]
	}
	fmt.Println(greeting.Hello(name))
}
