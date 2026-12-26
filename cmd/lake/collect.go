package main

import (
	"bytes"
	"context"
	"encoding/json"
	"errors"
	"io"
	"net"
	"net/http"
	"net/url"
	"os"
	"regexp"
	"strings"
	"time"

	"github.com/temoto/robotstxt"
	"golang.org/x/net/html"
)

type chem struct{ CID, CAS, InchiKey string }

func (a chem) same(b chem) bool {
	shared := false
	for _, pair := range [][2]string{{a.CID, b.CID}, {a.CAS, b.CAS}, {a.InchiKey, b.InchiKey}} {
		x, y := strings.TrimSpace(pair[0]), strings.TrimSpace(pair[1])
		if x != "" && y != "" {
			if x != y {
				return false
			}
			shared = true
		}
	}
	return shared
}
func span(text, value string) bool {
	if strings.TrimSpace(value) == "" {
		return false
	}
	value = strings.TrimSpace(value)
	left := `(^|[^\pL\pN])`
	if regexp.MustCompile(`^[\pN.,]`).MatchString(value) {
		left = `(^|[^\pL\pN.,+−–/-])`
		if regexp.MustCompile(`[+−–/-]\s+` + regexp.QuoteMeta(value)).MatchString(text) {
			return false
		}
	}
	return regexp.MustCompile(left + regexp.QuoteMeta(value) + `($|[^\pL\pN/.,]|[.,]($|[^\pN]))`).MatchString(text)
}

var privatePath = regexp.MustCompile("(?i)(login|sign[-_]?in|register|account|auth|session|password|profile|admin|conta|entrar|cadastro|perfil|dashboard|checkout|token|secret)")

func allowed(raw string, hosts map[string]bool) bool {
	u, err := url.Parse(raw)
	return err == nil && u.Scheme == "https" && u.User == nil && hosts[u.Host] && u.Port() == "" && u.RawQuery == "" && u.Fragment == "" && !strings.ContainsAny(u.Path, "%\\") && !privatePath.MatchString(u.Path)
}

type collector struct {
	hosts  map[string]bool
	cache  map[string][]byte
	last   map[string]time.Time
	client *http.Client
}

const bot = "XCoachCatalog"

func newCollector(hosts map[string]bool) *collector {
	dial := func(ctx context.Context, network, addr string) (net.Conn, error) {
		host, port, err := net.SplitHostPort(addr)
		if err != nil || port != "443" || !hosts[host] {
			return nil, invalid
		}
		ips, err := net.DefaultResolver.LookupIPAddr(ctx, host)
		if err != nil {
			return nil, invalid
		}
		for _, ip := range ips {
			if !ip.IP.IsGlobalUnicast() || ip.IP.IsPrivate() || ip.IP.IsLoopback() || ip.IP.IsLinkLocalUnicast() {
				continue
			}
			return (&net.Dialer{}).DialContext(ctx, network, net.JoinHostPort(ip.IP.String(), port))
		}
		return nil, invalid
	}
	client := &http.Client{Transport: &http.Transport{DialContext: dial}, Timeout: 15 * time.Second, CheckRedirect: func(*http.Request, []*http.Request) error { return http.ErrUseLastResponse }}
	return &collector{hosts, map[string][]byte{}, map[string]time.Time{}, client}
}
func (c *collector) fetch(raw string) ([]byte, error) {
	if !allowed(raw, c.hosts) {
		return nil, invalid
	}
	if b, ok := c.cache[raw]; ok {
		return b, nil
	}
	req, err := http.NewRequest("GET", raw, nil)
	if err != nil {
		return nil, invalid
	}
	host := req.URL.Host
	time.Sleep(time.Until(c.last[host].Add(2 * time.Second)))
	c.last[host] = time.Now()
	req.Header.Set("User-Agent", bot)
	res, err := c.client.Do(req)
	if err != nil {
		return nil, invalid
	}
	defer res.Body.Close()
	if res.StatusCode != 200 {
		return nil, invalid
	}
	data, err := io.ReadAll(io.LimitReader(res.Body, 2<<20))
	if err != nil || len(data) >= 2<<20 {
		return nil, invalid
	}
	c.cache[raw] = data
	return data, nil
}

type request struct{ URL, Source, Class, Quote string }
type evidence struct{ Source, Class, Locator, Span string }

var opaque = regexp.MustCompile("^[a-z0-9]+(-[a-z0-9]+)*$")

func (c *collector) extract(r request) evidence {
	gap := evidence{Locator: digest([]byte(r.URL))}
	if !allowed(r.URL, c.hosts) || !opaque.MatchString(r.Source) || !opaque.MatchString(r.Class) || len(r.Quote) > 900 || strings.TrimSpace(r.Quote) == "" {
		return gap
	}
	gap.Source = r.Source
	gap.Class = r.Class
	u, _ := url.Parse(r.URL)
	rules, err := c.fetch("https://" + u.Host + "/robots.txt")
	if err != nil {
		return gap
	}
	robots, err := robotstxt.FromBytes(rules)
	if err != nil || !robots.TestAgent(u.EscapedPath(), bot) {
		return gap
	}
	page, err := c.fetch(r.URL)
	if err != nil {
		return gap
	}
	root, err := html.Parse(bytes.NewReader(page))
	if err != nil {
		return gap
	}
	found := false
	for n := range root.Descendants() {
		if n.Type == html.ElementNode && n.Data == "form" {
			return gap
		}
		if n.Type != html.TextNode || n.Parent == nil {
			continue
		}
		switch n.Parent.Data {
		case "p", "li", "td", "th", "span", "article", "div":
			if span(n.Data, r.Quote) {
				found = true
			}
		}
	}
	if found && !strings.Contains(r.Quote, "://") {
		gap.Span = r.Quote
	}
	return gap
}

func collect(guardPath string) error {
	secret := os.Getenv("LAKE_PUBLIC_HOSTS")
	patterns, err := os.ReadFile(guardPath)
	names := strings.Split(string(patterns), "\n")
	if err != nil || guard(nil, names) != nil || strings.TrimSpace(secret) == "" {
		return errors.New("private hosts and guard required")
	}
	hosts := map[string]bool{}
	for _, h := range strings.Fields(secret) {
		hosts[h] = true
		names = append(names, h)
	}
	c := newCollector(hosts)
	var requests []request
	if json.NewDecoder(io.LimitReader(os.Stdin, 1<<20)).Decode(&requests) != nil || len(requests) > 100 {
		return invalid
	}
	for _, r := range requests {
		e := c.extract(r)
		b, err := json.Marshal(e)
		if err != nil || guard(b, names) != nil {
			return invalid
		}
		if err = json.NewEncoder(os.Stdout).Encode(e); err != nil {
			return err
		}
	}
	return nil
}
