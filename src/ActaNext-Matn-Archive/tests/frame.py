"""Playwright-only transport for the multi-megabyte standalone training page.
Keep the original sandbox. Build the unchanged string in the QA parent, set
srcdoc once, never echo the entire application back over the test driver.
"""


def put(shell, source, selector=".fl-board"):
    target = shell.locator("iframe")
    if target.get_attribute("sandbox") != "allow-scripts" or target.count() != 1:
        raise ValueError("Unintended QA frame policy")
    node = target.element_handle()
    node.evaluate("el=>{el.__qaPieces=[]}")
    piece = 96 * 1024
    for offset in range(0, len(source), piece):
        node.evaluate("(el, part)=>{el.__qaPieces.push(part)}", source[offset : offset + piece])
    count = node.evaluate("""el=>{
        const value=el.__qaPieces.join('');
        delete el.__qaPieces;
        el.srcdoc=value;
        return el.srcdoc.length;
    }""")
    if count != len(source.encode("utf-16-le")) // 2:
        raise ValueError("Incomplete standalone document")
    # Bootstrapping the full nested offline application is a separate prerequisite.
    # The inherited action/assertion limits remain unchanged after the board loads.
    shell.frame_locator("iframe").locator(selector).wait_for(state="visible", timeout=65000)
