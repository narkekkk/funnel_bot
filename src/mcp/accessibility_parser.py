"""
Accessibility Tree Parser for MCP Integration

This module parses YAML accessibility trees from Playwright MCP server
and provides structured element mapping for AI analysis.
"""

import re
import logging
from typing import Dict, List, Any, Optional, Tuple
from dataclasses import dataclass


@dataclass
class AccessibilityElement:
    """Represents a single element in the accessibility tree."""
    ref: str
    role: str
    name: Optional[str] = None
    level: Optional[int] = None
    cursor: Optional[str] = None
    url: Optional[str] = None
    children: Optional[List['AccessibilityElement']] = None
    indent_level: int = 0
    raw_line: str = ""
    parent: Optional['AccessibilityElement'] = None
    path: Optional[List[str]] = None
    
    def __post_init__(self):
        if self.children is None:
            self.children = []
        if self.path is None:
            self.path = []
    
    def is_interactive(self) -> bool:
        """Check if element is interactive (clickable)."""
        interactive_roles = {
            'button', 'link', 'radio', 'checkbox', 'textbox', 'combobox',
            'listbox', 'option', 'menuitem', 'tab', 'slider'
        }
        return (
            self.role in interactive_roles or
            self.cursor == "pointer" or
            bool(self.url)
        )
    
    def get_description(self) -> str:
        """Get human-readable description for the element."""
        # Ensure we have safe values
        safe_role = self.role or "unknown"
        safe_ref = self.ref or "unknown"
        safe_name = self.name or ""
        
        if safe_name:
            return f"{safe_name} {safe_role}"
        elif safe_role == "generic":
            return f"Generic element {safe_ref}"
        else:
            return f"{safe_role.title()} {safe_ref}"
    
    def is_in_banner(self) -> bool:
        """Check if element is inside a banner section."""
        return any('banner' in role.lower() for role in (self.path or []))
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary for JSON serialization."""
        return {
            "ref": self.ref,
            "role": self.role,
            "name": self.name,
            "level": self.level,
            "cursor": self.cursor,
            "url": self.url,
            "interactive": self.is_interactive(),
            "description": self.get_description(),
            "children_count": len(self.children or []),
            "path": self.path or [],
            "is_in_banner": self.is_in_banner()
        }


class AccessibilityTreeParser:
    """Parser for YAML accessibility trees from MCP server."""
    
    def __init__(self):
        self.logger = logging.getLogger(__name__)
        self.elements = {}  # ref -> AccessibilityElement
        self.root_elements = []
        
    def parse_mcp_response(self, mcp_response: Dict[str, Any]) -> Dict[str, Any]:
        """
        Parse MCP response and extract accessibility tree.
        
        Args:
            mcp_response: Response from MCP server
            
        Returns:
            Dict containing parsed accessibility data
        """
        try:
            # Log raw response for debugging
            self.logger.debug(f"Raw MCP response structure: {type(mcp_response)}")
            if isinstance(mcp_response, dict):
                self.logger.debug(f"MCP response keys: {list(mcp_response.keys())}")
            
            if not isinstance(mcp_response, dict) or "content" not in mcp_response:
                self.logger.error(f"Invalid MCP response format: {mcp_response}")
                return {"error": "Invalid MCP response format"}
            
            content = mcp_response["content"]
            if not isinstance(content, list) or len(content) == 0:
                self.logger.error(f"No content in MCP response: {content}")
                return {"error": "No content in MCP response"}
            
            text_content = content[0].get("text", "")
            if not text_content:
                self.logger.error("No text content in MCP response")
                return {"error": "No text content in MCP response"}
            
            # Log raw text content for debugging (truncated)
            self.logger.debug(f"Raw text content preview: {text_content[:300]}...")
            
            # Extract YAML accessibility tree
            yaml_content = self._extract_yaml_content(text_content)
            if not yaml_content:
                self.logger.error("No YAML accessibility tree found after trying all patterns")
                # Log more details for debugging
                self.logger.debug(f"Full text content: {text_content}")
                return {"error": "No YAML accessibility tree found"}
            
            # Parse the YAML tree
            parsed_elements = self._parse_yaml_tree(yaml_content)
            
            # Extract interactive elements
            interactive_elements = self._get_interactive_elements()
            
            return {
                "success": True,
                "yaml_content": yaml_content,
                "total_elements": len(self.elements),
                "interactive_elements": interactive_elements,
                "root_elements": [elem.to_dict() for elem in self.root_elements],
                "page_info": self._extract_page_info(text_content)
            }
            
        except Exception as e:
            self.logger.error(f"Error parsing MCP response: {e}")
            return {"error": f"Parsing failed: {str(e)}"}
    
    def _extract_yaml_content(self, text_content: str) -> str:
        """Extract YAML content from MCP response text."""
        # Try multiple patterns to find YAML content
        patterns = [
            "```yaml",      # Standard format
            "``` yaml",     # With space
            "```\nyaml",    # Newline after backticks
            "- Page Snapshot\n```yaml",  # MCP specific format
        ]
        
        for pattern in patterns:
            yaml_start = text_content.find(pattern)
            if yaml_start != -1:
                # Find the actual start of YAML content
                yaml_content_start = text_content.find("\n", yaml_start) + 1
                if yaml_content_start == 0:  # No newline found
                    yaml_content_start = yaml_start + len(pattern)
                
                # Find the end of the YAML block
                yaml_end = text_content.find("```", yaml_content_start)
                if yaml_end == -1:
                    # Try to find end of response if no closing backticks
                    yaml_end = len(text_content)
                
                yaml_content = text_content[yaml_content_start:yaml_end].strip()
                
                # Validate that we have actual YAML content
                if yaml_content and ("-" in yaml_content or yaml_content.startswith(" ")):
                    self.logger.debug(f"Found YAML content using pattern: {pattern}")
                    return yaml_content
        
        # Fallback: Try to extract anything that looks like accessibility tree
        # Look for lines starting with "- " which indicate YAML list items
        lines = text_content.split('\n')
        yaml_lines = []
        in_yaml_section = False
        
        for line in lines:
            # Start collecting when we see YAML-like content
            if line.strip().startswith('- ') and ('[ref=' in line or 'generic' in line or 'button' in line):
                in_yaml_section = True
                yaml_lines.append(line)
            elif in_yaml_section and (line.strip().startswith('- ') or line.startswith('  ')):
                yaml_lines.append(line)
            elif in_yaml_section and line.strip() == '':
                yaml_lines.append(line)  # Keep empty lines in YAML
            elif in_yaml_section and not line.strip().startswith('- ') and line.strip():
                # Stop when we hit non-YAML content
                break
        
        if yaml_lines:
            fallback_content = '\n'.join(yaml_lines).strip()
            if fallback_content:
                self.logger.debug("Extracted YAML using fallback pattern matching")
                return fallback_content
        
        self.logger.warning("No YAML accessibility tree found in MCP response")
        self.logger.debug(f"Response content preview: {text_content[:200]}...")
        return ""
    
    def _extract_page_info(self, text_content: str) -> Dict[str, str]:
        """Extract page URL and title from MCP response."""
        page_info = {}
        
        # Extract URL
        url_match = re.search(r'Page URL: (.+)', text_content)
        if url_match:
            page_info["url"] = url_match.group(1).strip()
        
        # Extract title
        title_match = re.search(r'Page Title: (.+)', text_content)
        if title_match:
            page_info["title"] = title_match.group(1).strip()
        
        return page_info
    
    def _parse_yaml_tree(self, yaml_content: str) -> List[AccessibilityElement]:
        """Parse YAML accessibility tree into structured elements."""
        self.elements = {}
        self.root_elements = []
        
        lines = yaml_content.split('\n')
        element_stack = []  # Stack to track nesting: (element, indent, path)
        
        for line in lines:
            if not line.strip():
                continue
            
            # Calculate indentation level
            indent = len(line) - len(line.lstrip())
            
            # Pop elements from stack based on indentation
            while element_stack and element_stack[-1][1] >= indent:
                element_stack.pop()
            
            # Parse element line
            element = self._parse_element_line(line, indent)
            if not element:
                continue
            
            # Build path from parent elements
            if element_stack:
                parent_element, parent_indent, parent_path = element_stack[-1]
                element.path = parent_path + [parent_element.role]
                element.parent = parent_element
                parent_element.children.append(element)
            else:
                element.path = []
                self.root_elements.append(element)
            
            # Add to elements dictionary
            self.elements[element.ref] = element
            
            # Add to stack for potential children
            element_stack.append((element, indent, element.path))
        
        return self.root_elements
    
    def _parse_element_line(self, line: str, indent: int) -> Optional[AccessibilityElement]:
        """Parse a single line of YAML accessibility tree."""
        try:
            # Remove leading dash and whitespace
            content = line.strip().lstrip('- ')
            
            if not content:
                return None
            
            # Parse basic structure: role "name" [attributes]
            element = AccessibilityElement(
                ref="",
                role="",
                indent_level=indent,
                raw_line=line
            )
            
            # Extract role (first word before space or [)
            role_match = re.match(r'^(\w+)', content)
            if role_match:
                element.role = role_match.group(1)
            
            # Extract ref attribute
            ref_match = re.search(r'\[ref=([^\]]+)\]', content)
            if ref_match:
                element.ref = ref_match.group(1)
            
            # Extract name (quoted text)
            name_match = re.search(r'"([^"]*)"', content)
            if name_match:
                element.name = name_match.group(1)
            
            # Extract level attribute
            level_match = re.search(r'\[level=(\d+)\]', content)
            if level_match:
                element.level = int(level_match.group(1))
            
            # Extract cursor attribute
            cursor_match = re.search(r'\[cursor=([^\]]+)\]', content)
            if cursor_match:
                element.cursor = cursor_match.group(1)
            
            # Extract URL
            url_match = re.search(r'/url: (.+)', content)
            if url_match:
                element.url = url_match.group(1).strip()
            
            # Only return elements with ref (actual DOM elements)
            if element.ref:
                return element
            
            return None
            
        except Exception as e:
            self.logger.debug(f"Error parsing line '{line}': {e}")
            return None
    
    def _get_interactive_elements(self) -> List[Dict[str, Any]]:
        """Get all interactive elements from parsed tree."""
        interactive = []
        
        for element in self.elements.values():
            if element.is_interactive():
                interactive.append(element.to_dict())
        
        return interactive
    
    def find_elements_by_role(self, role: str) -> List[AccessibilityElement]:
        """Find elements by role."""
        return [elem for elem in self.elements.values() if elem.role == role]
    
    def find_elements_by_name(self, name: str, partial: bool = True) -> List[AccessibilityElement]:
        """Find elements by name."""
        if partial:
            return [elem for elem in self.elements.values() 
                   if elem.name and name.lower() in elem.name.lower()]
        else:
            return [elem for elem in self.elements.values() 
                   if elem.name and elem.name.lower() == name.lower()]
    
    def find_clickable_elements(self) -> List[AccessibilityElement]:
        """Find all clickable elements."""
        return [elem for elem in self.elements.values() if elem.is_interactive()]
    
    def get_element_by_ref(self, ref: str) -> Optional[AccessibilityElement]:
        """Get element by reference ID."""
        return self.elements.get(ref)
    
    def get_element_context(self, ref: str, levels: int = 2) -> Dict[str, Any]:
        """Get context around an element (parent/children info)."""
        element = self.get_element_by_ref(ref)
        if not element:
            return {"error": f"Element {ref} not found"}
        
        # This is a simplified version - would need to track parent relationships
        # for full context implementation
        children = element.children or []
        return {
            "element": element.to_dict(),
            "children": [child.to_dict() for child in children[:5]],  # Limit children
            "siblings_info": f"Element is at indent level {element.indent_level}"
        }
    
    def to_summary(self) -> Dict[str, Any]:
        """Generate a summary of the accessibility tree."""
        role_counts = {}
        for element in self.elements.values():
            role_counts[element.role] = role_counts.get(element.role, 0) + 1
        
        interactive_count = len(self.find_clickable_elements())
        
        return {
            "total_elements": len(self.elements),
            "interactive_elements": interactive_count,
            "role_distribution": role_counts,
            "has_buttons": "button" in role_counts,
            "has_links": "link" in role_counts,
            "has_form_elements": any(role in role_counts for role in ["textbox", "combobox", "checkbox", "radio"])
        }

    def _extract_element_details(self, element_line: str) -> Dict[str, Any]:
        """Extract detailed information from an element line."""
        element_info = {
            'description': '',
            'ref': None,
            'role': '',
            'level': 0,
            'is_in_banner': False,
            'states': {},  # Added to capture element states
            'aria_attributes': {}  # Added to capture aria attributes
        }
        
        # Calculate indentation level
        element_info['level'] = (len(element_line) - len(element_line.lstrip())) // 2
        
        # Extract the main description
        line = element_line.strip()
        if line.startswith('- '):
            line = line[2:]
        
        # Extract ref if present
        ref_match = re.search(r'\[ref=([^\]]+)\]', line)
        if ref_match:
            element_info['ref'] = ref_match.group(1)
            line = re.sub(r'\[ref=[^\]]+\]', '', line).strip()
        
        # Extract role information
        role_patterns = [
            r'role="([^"]*)"',
            r'role=([^\s]+)',
            r'\b(button|textbox|checkbox|radio|link|heading|banner|generic|image|list|listitem)\b'
        ]
        
        for pattern in role_patterns:
            role_match = re.search(pattern, line, re.IGNORECASE)
            if role_match:
                element_info['role'] = role_match.group(1).lower()
                break
        
        # Extract state information
        state_patterns = {
            'selected': r'aria-selected="([^"]*)"',
            'checked': r'aria-checked="([^"]*)"',
            'pressed': r'aria-pressed="([^"]*)"',
            'expanded': r'aria-expanded="([^"]*)"',
            'disabled': r'aria-disabled="([^"]*)"',
            'hidden': r'aria-hidden="([^"]*)"'
        }
        
        for state_name, pattern in state_patterns.items():
            state_match = re.search(pattern, line, re.IGNORECASE)
            if state_match:
                element_info['states'][state_name] = state_match.group(1).lower()
                element_info['aria_attributes'][f'aria-{state_name}'] = state_match.group(1).lower()
        
        # Check for other state indicators
        if 'disabled' in line.lower():
            element_info['states']['disabled'] = 'true'
        if 'selected' in line.lower():
            element_info['states']['selected'] = 'true'
        if 'checked' in line.lower():
            element_info['states']['checked'] = 'true'
        
        # Check if element is in banner
        if 'banner' in line.lower():
            element_info['is_in_banner'] = True
        
        # Clean up description
        # Remove technical attributes and keep human-readable text
        cleaned_line = re.sub(r'\[ref=[^\]]+\]', '', line)
        cleaned_line = re.sub(r'aria-[^=]+="[^"]*"', '', cleaned_line)
        cleaned_line = re.sub(r'role="[^"]*"', '', cleaned_line)
        cleaned_line = re.sub(r'\s+', ' ', cleaned_line).strip()
        
        element_info['description'] = cleaned_line
        
        return element_info