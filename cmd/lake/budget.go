package main

import (
	"os"
	"os/exec"
	"path/filepath"
	"runtime"
	"strings"
	"syscall"
)

func lease(dir string) (*os.File, error) {
	if err := os.MkdirAll(dir, 0700); err != nil {
		return nil, err
	}
	f, err := os.OpenFile(filepath.Join(dir, "model.lock"), os.O_CREATE|os.O_RDWR, 0600)
	if err != nil {
		return nil, err
	}
	if err = syscall.Flock(int(f.Fd()), syscall.LOCK_NB|syscall.LOCK_EX); err != nil {
		f.Close()
		return nil, err
	}
	return f, nil
}

func reserve() (*os.File, error) {
	if runtime.GOOS == "darwin" {
		b, err := exec.Command("/usr/sbin/sysctl", "-n", "kern.memorystatus_vm_pressure_level").Output()
		if err != nil || strings.TrimSpace(string(b)) != "1" {
			return nil, invalid
		}
	}
	home, err := os.UserHomeDir()
	if err != nil {
		return nil, err
	}
	return lease(filepath.Join(home, ".cache", "xcoach-lake"))
}
