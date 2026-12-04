from Bitmap import Bitmap
from elements import Element


class Scene:
    """
    One full screen's worth of content, built from elements (text, graphics...).
    Nothing is drawn until render() is called, so elements can be changed,
    moved or removed freely in between.
    """
    def __init__(self, width=112, height=16, elements=None):
        self.width = width
        self.height = height
        self.elements: list[Element] = list(elements) if elements else []

    def add(self, element: Element) -> Element:
        """Add an element on top of the existing ones. Returns it so it can be edited later."""
        self.elements.append(element)
        return element

    def remove(self, element: Element):
        self.elements.remove(element)

    def render(self) -> Bitmap:
        """Draw every element, in order, onto a blank full-screen bitmap."""
        frame = Bitmap(self.width, self.height)
        for element in self.elements:
            frame.blit(element.render(), element.x, element.y)
        return frame
